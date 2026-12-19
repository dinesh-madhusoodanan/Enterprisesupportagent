# Enterprise Support AI Agent

A grounded, human-gated support agent for Microsoft 365, Entra ID, Intune, Teams and SharePoint tickets. It drafts cited 4-part answers from version-stamped documentation, blocks anything it can't prove, and keeps a Support Engineer in the loop on every reply until accuracy reaches 95% over 200 reviews.

| Document | What it covers |
|---|---|
| [docs/PRD.md](docs/PRD.md) | Product requirements v1.1 (R-1 to R-12, scenarios S-1 to S-9, decisions D-1 to D-6) |
| [docs/architecture.md](docs/architecture.md) | Components, pipeline, data model, API, security, telemetry, deployment, known limits |
| [docs/design.md](docs/design.md) | UX per surface, mapped to the UX mocks with screenshots of the built screens; agent design and decisions |
| [docs/use-cases.md](docs/use-cases.md) | UC-1 to UC-9 (one per scenario), cross-cutting cases, traceability to tests |
| [docs/run-locally.md](docs/run-locally.md) | Run on your own machine, grounded in Microsoft's public support articles |

## Surfaces

| Persona | Route |
|---|---|
| Customer (IT admin) | `/support`, `/support/ticket/:id` |
| Support Engineer | `/console/queue`, `/console/ticket/:id` |
| Team Lead | `/console/analytics` + Grafana on :3001 |
| Engineering ICM Owner | `/incident`, `/incident/:id` |
| Forward Deployed Engineer | `/fde`, `/fde/tenant/:id` |

Sign-in is a demo persona picker on `/` (no real auth in this build).

## Run it locally (no Docker)

Requires Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22+, pnpm 10 and git. One command does everything, including indexing Microsoft's public support articles ([MicrosoftDocs/SupportArticles-docs](https://github.com/MicrosoftDocs/SupportArticles-docs), the source of learn.microsoft.com/troubleshoot) for grounding. Full guide: [docs/run-locally.md](docs/run-locally.md).

```powershell
copy .env.example .env                                   # optional: LLM_PROVIDER=anthropic + key
powershell -ExecutionPolicy Bypass -File scripts\run-local.ps1   # Windows
```

```bash
scripts/run-local.sh                                     # macOS / Linux / WSL
```

Or step by step:

```bash
pnpm install
cd backend && uv sync
uv run python -m app.seed --reset          # SQLite at backend/support_agent.db, all demo scenarios
uv run python -m app.msdocs sync           # index Microsoft support articles (about 1,300, a few seconds)
uv run uvicorn app.main:app --port 8000    # API
# in another terminal, from the repo root
pnpm dev                                   # web on http://localhost:3000
```

## Run the full stack (Docker Compose)

```bash
docker compose up -d --build
```

Web :3000, API :8000, Grafana :3001 (admin/admin), Prometheus :9090, Tempo :3200, PostgreSQL + pgvector :5432.

## LLM provider

The default provider is `offline`: deterministic drafting and judging from retrieved passages, so the demo and tests need no key.

| `LLM_PROVIDER` | Extra settings |
|---|---|
| `offline` (default) | none |
| `anthropic` | `ANTHROPIC_API_KEY`; `LLM_MODEL` defaults to `claude-opus-5-5` |
| `openai_compatible` | `OPENAI_COMPATIBLE_BASE_URL` (for example a self-hosted vLLM) and `LLM_MODEL` |

Other settings (thresholds, prices, OTel endpoint) are in `backend/app/config.py`. Don't commit keys; pass them through the environment.

## Tests

```bash
cd backend && uv run pytest -q && uv run ruff check . && uv run mypy .
pnpm --filter frontend test && pnpm typecheck && pnpm lint
pnpm e2e        # Playwright: seeds its own database, builds and starts both servers
```

If your Playwright browser version differs, point it at a local Chromium with `PW_CHROMIUM_PATH=/path/to/chromium`.

## Demo script (about 10 minutes)

1. **Customer** (Fabrikam): open a new case, paste a connection string into Logs, and watch it turn into `HIDDEN: Connection String Secret` before submit.
2. **Support Engineer**: open "Finance mail to customers bouncing", see the blocked `-BypassIPReputation` step, click **Use suggested step**, then **Approve & Send**.
3. **Customer**: open the same case, read the 4-part fix, click **This fixed it, close case**.
4. **Support Engineer**: open "Sign-in failures across EU offices" (reclassified to Sev A) and click **Escalate to ICM**.
5. **ICM Owner**: review the 37-ticket blast radius and DEP-48213, run the brand check, approve the statement. Then mark the AADSTS53003 ticket as a false escalation.
6. **FDE** (Contoso): replay is 91.0%, step-up locked, Intune hotspot 40%. Index the proxy-bypass runbook, run the 200-ticket replay, and watch the hotspot clear.
7. **Team Lead**: `/console/analytics` and the Grafana dashboard.
