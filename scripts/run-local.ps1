<#
.SYNOPSIS
  Run the Enterprise Support AI Agent on this Windows machine, grounded in Microsoft's public
  support articles (learn.microsoft.com/troubleshoot, from MicrosoftDocs/SupportArticles-docs).

.DESCRIPTION
  1. Checks prerequisites (Python 3.12+, uv, Node 22+, pnpm, git).
  2. Installs backend and frontend dependencies.
  3. Creates and seeds the local SQLite database (demo tenants and scenarios) if it doesn't exist.
  4. Downloads and indexes the Microsoft support articles (first run only, unless -RefreshDocs).
  5. Starts the API (http://localhost:8000) in a new window and the web app (http://localhost:3000) here.

  Settings come from .env in the repo root (copy .env.example). Set LLM_PROVIDER=anthropic and
  ANTHROPIC_API_KEY there to draft with Claude instead of the built-in offline drafter.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\run-local.ps1
.EXAMPLE
  .\scripts\run-local.ps1 -Reset -RefreshDocs
#>
param(
  [switch]$Reset,        # drop and reseed the database (also removes indexed articles, which are re-synced)
  [switch]$RefreshDocs,  # pull the latest Microsoft articles and re-index them
  [switch]$SkipInstall,  # skip uv sync / pnpm install
  [switch]$ApiOnly       # start only the API
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"

function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
    Write-Host "Missing '$cmd'. $hint" -ForegroundColor Red
    exit 1
  }
}
Need "uv"   "Install: powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`""
Need "git"  "Install Git for Windows: winget install --id Git.Git -e"
if (-not $ApiOnly) {
  Need "node" "Install Node.js 22+: winget install OpenJS.NodeJS.LTS"
  Need "pnpm" "Install pnpm: npm install -g pnpm@10  (or: corepack enable)"
}

# Load .env into this process (child processes inherit it).
$EnvFile = Join-Path $Root ".env"
if (Test-Path $EnvFile) {
  Get-Content $EnvFile | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$') {
      $val = $Matches[2].Trim('"').Trim("'")
      if ($val -ne "") { [Environment]::SetEnvironmentVariable($Matches[1], $val, "Process") }
    }
  }
  Write-Host "Loaded settings from .env"
} else {
  Write-Host "No .env found; using defaults (offline drafter). Copy .env.example to .env to change." -ForegroundColor Yellow
}
$env:PYTHONUTF8 = "1"
if (-not $env:LLM_PROVIDER) { $env:LLM_PROVIDER = "offline" }
if (-not $env:MSDOCS_PRODUCTS) { $env:MSDOCS_PRODUCTS = "exchange,entra,intune,teams,sharepoint,m365" }
if ($env:LLM_PROVIDER -eq "anthropic" -and -not $env:ANTHROPIC_API_KEY) {
  Write-Host "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is empty. Add it to .env." -ForegroundColor Red
  exit 1
}

Push-Location $Backend
try {
  if (-not $SkipInstall) {
    Write-Host "`n== Installing backend dependencies" -ForegroundColor Cyan
    uv sync
    if ($LASTEXITCODE) { throw "uv sync failed" }
  }

  Write-Host "`n== Database" -ForegroundColor Cyan
  if ($Reset) { uv run python -m app.seed --reset } else { uv run python -m app.seed }
  if ($LASTEXITCODE) { throw "seeding failed" }

  Write-Host "`n== Microsoft support articles ($env:MSDOCS_PRODUCTS)" -ForegroundColor Cyan
  if ($RefreshDocs -or $Reset) {
    uv run python -m app.msdocs sync --products $env:MSDOCS_PRODUCTS
  } else {
    uv run python -m app.msdocs sync --products $env:MSDOCS_PRODUCTS --if-empty
  }
  if ($LASTEXITCODE) { throw "Microsoft docs sync failed" }
  uv run python -m app.msdocs status

  Write-Host "`n== Starting API on http://localhost:8000 (new window, LLM_PROVIDER=$env:LLM_PROVIDER)" -ForegroundColor Cyan
  Start-Process powershell -WorkingDirectory $Backend -ArgumentList @(
    "-NoExit", "-Command", "uv run uvicorn app.main:app --port 8000"
  )
} finally {
  Pop-Location
}

if ($ApiOnly) { exit 0 }

Push-Location $Root
try {
  if (-not $SkipInstall) {
    Write-Host "`n== Installing frontend dependencies" -ForegroundColor Cyan
    pnpm install
    if ($LASTEXITCODE) { throw "pnpm install failed" }
  }
  Write-Host "`n== Starting web app on http://localhost:3000 (Ctrl+C to stop; close the API window too)" -ForegroundColor Cyan
  pnpm dev
} finally {
  Pop-Location
}
