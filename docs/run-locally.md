# Run the agent locally with Microsoft support docs

This guide runs the full agent on your own machine (API, web app and SQLite database) and grounds its answers in Microsoft's public troubleshooting articles, the same content published at [learn.microsoft.com/troubleshoot](https://learn.microsoft.com/troubleshoot/).

## Where the grounding data comes from

Microsoft publishes those support articles as Markdown in the public GitHub repository [MicrosoftDocs/SupportArticles-docs](https://github.com/MicrosoftDocs/SupportArticles-docs) under CC-BY-4.0. `python -m app.msdocs sync`:

1. Does a shallow, Markdown-only git checkout of the product folders you choose into `backend/.cache/msdocs` (about 20 MB).
2. Converts each article: drops Learn-only markup (includes, image blocks, zone pivots), turns `[!NOTE]` alerts into plain notes, and rewrites relative links to absolute learn.microsoft.com URLs.
3. Splits each article on its `##` headings (long sections are split further) and indexes every section as a global grounding source with:
   - the article's learn.microsoft.com URL, so every citation in a draft has an **Open source** link
   - a version stamp `<ms.date>@<commit>`, so you can tell which revision a draft was grounded in
   - the CC-BY-4.0 license and the product (Exchange Online, Entra ID, Intune, Teams, SharePoint, Microsoft 365)

Re-running the sync pulls the latest commit and replaces the previously indexed articles. The small demo corpus in `backend/app/corpus` and any tenant runbooks stay as they are. A running API notices the change on its next query, so no restart is needed.

| Product key | Product | Folders in the repo | Articles (Dec 2026) |
|---|---|---|---|
| `exchange` | Exchange Online | `Exchange/ExchangeOnline`, `Exchange/ExchangeHybrid` | 537 |
| `entra` | Entra ID | `support/entra/entra-id` | 208 |
| `intune` | Intune | `support/mem/intune` | 123 |
| `teams` | Teams | `Teams` | 172 |
| `sharepoint` | SharePoint | `SharePoint/SharePointOnline`, `SharePoint/OneDrive` | 211 |
| `m365` | Microsoft 365 | `Microsoft365/admin` | 65 |
| `outlook` (not in the default set) | Outlook | `Outlook/classic-outlook-for-windows`, `Outlook/new-outlook-for-windows` | |

## Windows quick start

Install the prerequisites once (PowerShell):

```powershell
winget install --id Git.Git -e
winget install OpenJS.NodeJS.LTS
winget install --id Python.Python.3.12 -e
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
npm install -g pnpm@10
```

Open a new terminal so the tools are on PATH, then from the repo folder:

```powershell
copy .env.example .env          # optional: edit to use Claude instead of the offline drafter
powershell -ExecutionPolicy Bypass -File scripts\run-local.ps1
```

The script installs dependencies, seeds the demo database, downloads and indexes the Microsoft articles (first run only, a few seconds), opens the API in a second window on http://localhost:8000, and starts the web app on http://localhost:3000.

Options: `-RefreshDocs` pulls the latest articles, `-Reset` reseeds the database and re-indexes, `-SkipInstall` skips `uv sync` and `pnpm install`, `-ApiOnly` starts only the API.

If your repo folder is deep (for example inside OneDrive) and the sync fails with a path-too-long error, set `MSDOCS_CACHE_DIR=C:\msdocs` in `.env`.

## macOS, Linux or WSL

```bash
cp .env.example .env            # optional
scripts/run-local.sh            # --refresh-docs, --reset, --skip-install, --api-only
```

## Step by step (any OS)

```bash
pnpm install
cd backend
uv sync
uv run python -m app.seed                       # demo tenants and scenarios (add --reset to start over)
uv run python -m app.msdocs sync                # Microsoft support articles, default products
uv run python -m app.msdocs status              # what's indexed, per product
uv run uvicorn app.main:app --port 8000
# second terminal, repo root
pnpm dev
```

Other sync options:

```bash
uv run python -m app.msdocs sync --products exchange,entra       # only some products
uv run python -m app.msdocs sync --max-docs 200                  # quick trial
uv run python -m app.msdocs sync --source C:\src\SupportArticles-docs   # use a clone you already have
uv run python -m app.msdocs remove                               # drop the Microsoft articles again
```

Note that `app.seed --reset` drops the whole database, including the indexed articles, so run the sync again after a reset (the run scripts do this for you).

## Use Claude for drafting

By default drafts come from the built-in offline drafter, which assembles the reply from the retrieved passages without any model. It's good for checking retrieval and the review flow, but the wording is mechanical. To have Claude write the drafts from the same Microsoft passages, set these in `.env`:

```
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-opus-5-5
```

The model is told to use only the numbered passages and to cite one on every step; the grounding check then blocks any claim it can't tie to a passage. `LLM_PROVIDER=openai_compatible` with `OPENAI_COMPATIBLE_BASE_URL` works for a local model server instead.

## Try it

1. Open http://localhost:3000, choose **Enterprise customer** (Fabrikam), and open a new case, for example: product Teams, title "Users cannot sign in to Teams desktop", description "Several users get error code 0xCAA70004 when signing in to the Teams desktop client. Web client works."
2. Sign out, choose **Support Engineer**, and open the case from the review queue. The Citations panel lists the Microsoft articles the draft relies on, each with its revision and an **Open source** link to learn.microsoft.com.

## Docker

`docker compose up -d --build` now installs git in the API image and runs the same sync on first start (`MSDOCS_SYNC=1`, products from `MSDOCS_PRODUCTS`). The checkout is kept in the `msdocs` volume. Set `MSDOCS_SYNC=0` to skip it. To refresh later: `docker compose exec api uv run --no-dev python -m app.msdocs sync`.

## Limits

- Only the troubleshooting articles in SupportArticles-docs are indexed. Product documentation (for example the Entra or Intune admin docs in other MicrosoftDocs repositories) is not, so how-to questions with no troubleshooting article retrieve less.
- `[!INCLUDE]` snippets are dropped. In these folders they are disclaimers and feedback blurbs, not fixes.
- Retrieval uses the built-in hashed embeddings plus BM25. The first query after a sync takes a second or two to build the in-memory index; later queries take about 50 ms with the default products.
