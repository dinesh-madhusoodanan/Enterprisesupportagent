# Enterprise Support AI Agent: Architecture

Version 1.0, 2026-12-19. Source of truth for requirements: [PRD v1.1](PRD.md). UX source: the persona mocks in [ux/mocks](ux/mocks).

## 1. Purpose and scope

The Enterprise Support AI Agent drafts grounded, cited, brand-safe answers to Microsoft 365 / Entra / Intune support tickets. A human Support Engineer approves every reply until the system proves 95% accuracy over at least 200 reviews (decision D-2). It covers four personas on four coordinated surfaces (D-3):

| Persona | Surface | Route |
|---|---|---|
| Enterprise IT admin (customer) | Customer Support Portal | `/support`, `/support/ticket/:id` |
| Support Engineer / Team Lead | Review Console + Quality Analytics | `/console/queue`, `/console/ticket/:id`, `/console/analytics` |
| Engineering ICM Owner | ICM Incident View | `/incident`, `/incident/:id` |
| Forward Deployed Engineer (FDE) | Tenant Deployment Workspace | `/fde`, `/fde/tenant/:id` |

The stack is non-Azure and fully custom (D-1): no `azure-ai-projects` or `azure-search-documents`.

## 2. System context

```mermaid
flowchart LR
  subgraph Browser
    P[Customer Portal]:::ui
    C[Review Console]:::ui
    I[ICM Incident View]:::ui
    F[FDE Workspace]:::ui
  end
  P -- "redacted payload only" --> API
  C --> API
  I --> API
  F --> API
  API[FastAPI service] --> DB[(PostgreSQL 16 + pgvector 0.8.7)]
  API --> LLM{{LLM gateway: offline / Anthropic Claude / OpenAI-compatible e.g. vLLM}}
  API --> CRM[CRM adapter: Dynamics/DFM stub]
  API -- OTLP --> OTEL[OpenTelemetry Collector]
  OTEL --> PROM[Prometheus]
  OTEL --> TEMPO[Tempo]
  PROM --> G[Grafana 13.4.0 dashboards + 4 alert rules]
  TEMPO --> G
  classDef ui fill:#1b3358,color:#fff
```

The CRM stays the system of record. The agent reads and writes through `StubCRMAdapter` (`backend/app/services/crm_adapter.py`), which records each sync event so a real Dynamics adapter can replace it behind the same interface.

## 3. Repository layout

```
backend/            FastAPI app (Python 3.12, uv)
  app/config.py     env-driven settings (thresholds, model, prices, OTel)
  app/models.py     SQLAlchemy 2.1 models
  app/services/     agent pipeline and domain logic (one module per stage)
  app/routers/      support, console, incident, fde, analytics APIs
  app/corpus/       demo snapshot of MicrosoftDocs passages (CC-BY-4.0)
  app/seed.py       deterministic seed for all scenarios S-1 to S-9
  tests/            pytest suite (46 tests)
frontend/           Next.js 16.5 App Router, React 19.3, Tailwind 4.3
fixtures/           seed scenarios, deployments, tenant runbooks
infra/              OTel collector, Prometheus, Tempo, Grafana provisioning
tests/e2e/          Playwright persona specs
docker-compose.yml  full local stack
docs/               PRD, this document, design, use cases, UX mocks and screenshots
```

## 4. Backend components

| Module | Responsibility | PRD |
|---|---|---|
| `services/redaction.py` | Server-side secret and PII scrubbing (regex + Shannon entropy). Already-masked `[REDACTED:kind]` tokens are left alone. A secret that reaches the API sets `security_flag` and routes to security. | R-1 |
| `services/ingest.py` | Validates payload, persists severity, product, tier, SLA window; lists missing fields per product (for example `Missing: full NDR`) without inventing values; finds related open tickets and active incidents. | R-2 |
| `services/severity.py` | Rules that reclassify to Sev-A (service down for everyone, multi-office outage language, cluster size, security). | R-9 |
| `services/rag.py` | Hybrid retrieval: BM25 (0.55) + cosine over 1536-dim embeddings (0.45) + product boost, k=8. Every chunk carries repo, path, section, version stamp, license, `tenant_id`. Tenant isolation is enforced in SQL and re-checked in Python. | R-3 |
| `services/drafting.py` | Context synthesis, ranked hypotheses (1 primary + up to 2 secondary), and the fixed 4-part draft with numbered citations and a Turn-2 checklist, constrained by a JSON schema. | R-3, R-4 |
| `services/guardrails.py` | Faithfulness: every cmdlet and parameter must appear in a retrieved passage; citations required; URL allow-check. Immutable global redlines (customer blame, roadmap speculation, SLA/billing/legal commitments) plus tenant forbidden patterns. Each violation becomes a blocked-step flag with a grounded alternative. | R-5 |
| `services/tone.py` | 1–5 Likert on clarity, tone, helpfulness (LLM judge or offline heuristic) plus the enterprise-polish rubric. Blocks below mean 4.0 or on rubric FAIL (`TONE_THRESHOLD`). | R-6 |
| `services/pipeline.py` | Orchestrates the stages, wraps each in an OTel span, records latency and cost, and stores the failed stage if one breaks. A failed draft never reaches the customer. | R-2–R-6, R-11 |
| `services/hitl.py` | Accuracy census, the 95%/200 lock, flag resolution, edits with similarity scoring, review actions, `deliver()` (raises `GateError` without a human approval record unless autonomy is unlocked for that ticket type and tenant), and the customer-safe view. | R-7, R-8 |
| `services/incidents.py` | Clustering by signal (error code) + region within 24 h, deployment correlation, findings summary, statement brand check, propagation to pending drafts, false-escalation return, and a watchdog that escalates Sev-A tickets still pending after about 4.5 minutes. | R-9 |
| `services/replay.py` | Deterministic 200-ticket replay per tenant: accuracy, groundedness, guardrail leaks, Sev-A recall, per-product edit hotspots. | R-10 |
| `services/cohort.py` | Stable A/B/C cohort from a hash of the tenant id (A: control, engineer works without AI panels, the draft starts collapsed; B: AI draft + evidence rail + guardrails; C: AI draft + guardrails with the evidence rail collapsed). | R-11 |
| `services/llm_gateway.py` | Single entry point for model calls. Providers: `offline` (deterministic, default), `anthropic` (official SDK, `claude-opus-5-5`, structured JSON output, server-side refusal fallback), `openai_compatible` (self-hosted vLLM via httpx). Tracks tokens and $/ticket. | D-1, R-11 |
| `telemetry.py` | OTel tracer and meters; `ScrubbingSpanExporter` re-redacts every attribute before export. | R-11 |

### 4.1 Draft pipeline

```mermaid
sequenceDiagram
  participant Portal
  participant API as FastAPI
  participant Pipe as pipeline.process_ticket
  participant RAG
  participant LLM as LLM gateway
  participant DB
  Portal->>API: POST /api/support/tickets (already masked in browser)
  API->>API: server-side redaction, ingest (ticket.ingest)
  API-->>Portal: 201 (Under Specialist Review)
  API->>Pipe: background task
  Pipe->>Pipe: context.synthesize, severity check
  alt Sev-A / outage
    Pipe->>DB: draft status escalation_pending + findings summary
  else standard
    Pipe->>RAG: retrieve(tenant-isolated, k=8)
    Pipe->>LLM: rca.hypotheses, draft.generate
    Pipe->>Pipe: guardrail.check, tone.evaluate, grounding.cite
    Pipe->>DB: draft pending_review (flags, scores, citations, cost)
  end
  Note over API,DB: Engineer review (hitl.review) then response.deliver
```

### 4.2 HITL gate

* Accuracy = approved unchanged, or edited with text similarity ≥ 0.90 (Q-3). Rejects count as inaccurate. Escalations are excluded.
* Global lock: 95% over ≥ 200 reviews. Below the lock every delivery needs an approval record, which is enforced in `hitl.deliver()` and the API (403), not only in the UI.
* Above the lock, autonomy is per ticket type, only after the FDE requests a step-up and the tenant's replay is ≥ 95%.
* Approve & Send is disabled while any guardrail flag is unresolved or the tone gate fails. The API repeats the check (409).

## 5. Data model

```mermaid
erDiagram
  TENANT ||--o{ TICKET : has
  TENANT ||--o{ TENANT_GUARDRAIL : layers
  TENANT ||--o{ GROUNDING_SOURCE : "private runbooks"
  GROUNDING_SOURCE ||--o{ CHUNK : indexed
  TICKET ||--o{ DRAFT : versions
  DRAFT ||--o{ REVIEW_ACTION : reviewed
  INCIDENT ||--o{ TICKET : links
  TENANT ||--o{ REPLAY_RUN : evaluates
  TENANT ||--o{ DOC_GAP : files
  INCIDENT ||--o{ ESCALATION_OUTCOME : scores
```

Key fields: `Ticket.raw_payload_redacted` (only redacted text is stored), `Ticket.cohort`, `Ticket.security_flag`, `Draft.sections` / `original_sections` (for similarity), `Draft.guardrail_flags`, `Draft.tone_scores`, `Draft.citations` (version-stamped), `Chunk.embedding` (`Vector(1536)` on PostgreSQL, JSON on SQLite), `Chunk.tenant_id` (NULL means global).

## 6. API surface

All endpoints are under `/api`. Identity in this build is a header stub (`X-Persona`, `X-User-Id`, `X-Tenant-Id`); each router checks persona and tenant.

| Area | Endpoints |
|---|---|
| Support (customer) | `GET /support/meta`, `GET /support/service-health`, `POST /support/tickets`, `GET /support/tickets`, `GET /support/tickets/{id}`, `POST /support/tickets/{id}/actions` (close, reply, talk) |
| Console (engineer) | `GET /console/gate`, `GET /console/queue`, `GET /console/tickets/{id}`, `POST /console/drafts/{id}/flags/{flag}/resolve`, `PUT /console/drafts/{id}/sections`, `POST /console/drafts/{id}/review`, `POST /console/drafts/{id}/deliver`, `POST /console/tickets/{id}/escalate`, `POST /console/tickets/{id}/rerun` |
| Incident (ICM) | `GET /incidents`, `GET /incidents/{id}`, `POST /incidents/{id}/statement/check`, `POST /incidents/{id}/statement/approve`, `POST /incidents/{id}/false-escalation` |
| FDE | `GET /fde/tenants`, `GET /fde/tenants/{id}`, `POST .../sources`, `POST .../guardrails`, `POST .../guardrails/test`, `POST .../replay`, `POST .../doc-gaps`, `POST .../autonomy/request` |
| Analytics | `GET /analytics/summary`, `GET /analytics/prometheus` |

## 7. Security and privacy

1. **Browser first.** `frontend/lib/redaction.ts` masks secrets as the user types or pastes, and runs a final pass right before `fetch`. The raw value never sits in React state.
2. **Server second.** The API redacts again before persistence and flags the ticket for security if anything slipped through.
3. **Telemetry third.** Span attributes are scrubbed in-process (`ScrubbingSpanExporter`) and again in the collector (`attributes/scrub` processor).
4. **Reviewer privacy (D-5).** Customer views show only "Reviewed by a Microsoft Support Specialist". `customer_response()` uses an allow-list of fields, and the e2e suite checks the DOM for reviewer ids and internal fields.
5. **Tenant isolation.** Retrieval filters by `tenant_id` in SQL and again in Python. `test_rag_isolation.py` checks that a cross-tenant query returns 0 private chunks.

## 8. Observability

Ten spans: `ticket.ingest`, `context.synthesize`, `rca.hypotheses`, `draft.generate`, `guardrail.check`, `tone.evaluate`, `grounding.cite`, `hitl.review`, `response.deliver`, `escalate.route`, each tagged with `ticket_id`, `tenant_id`, `cohort`. Metrics include draft latency, customer review wait, guardrail block rate, faithfulness pass rate, tone mean, approval-without-edit rate, escalation latency, handle time and $/ticket. Grafana provisions one dashboard (19 panels, including a Tempo trace table) and four alert rules: accuracy < 70% sustained, guardrail leak > 0, Sev-A hand-off > 5 min, tone/CSAT correlation < 0.3.

## 9. Deployment

* **Local without Docker:** SQLite + `uvicorn` + `next dev` (see README).
* **Docker Compose:** `pgvector/pgvector:0.8.7-pg16`, `api`, `web`, `otel-collector-contrib:0.142.0`, `prometheus:v3.8.0`, `tempo:2.9.0`, `grafana:13.4.0` on port 3001. All image tags were checked against their registries.
* **Production (not in scope of this build):** blocked on compliance and data-residency sign-off for the target VPC (Q-6).

## 10. Known deviations and limits

| Item | What this build does | Why / next step |
|---|---|---|
| Embeddings | Deterministic hashed 1536-dim vectors; hybrid score computed in Python although the pgvector column is stored | Runs offline and reproducibly; swap `rag.embed()` for a real embedding model and push scoring into SQL |
| LLM | `offline` provider by default; Anthropic and OpenAI-compatible providers are implemented but were not exercised against a live endpoint here | Needs an API key or a vLLM endpoint |
| Corpus | Paraphrased demo snapshot of 8 MicrosoftDocs articles | Replace with a sync job over the three CC-BY-4.0 repos |
| Background work | FastAPI `BackgroundTasks` plus a watchdog sweep, no queue broker | Add a worker queue when volume needs it |
| Escalation routing policy | Contoso's "security -> SOC webhook" policy is stored and shown, not enforced | Wire to a real webhook |
| Tone/CSAT alert | Rule is provisioned but there is no CSAT data yet | Feed CSAT from the CRM |
| Auth | Persona header stub | Replace with Entra ID / OIDC |
| Docker | Compose config validates (`docker compose config -q`), but the stack was not started in the build environment (no Docker daemon) | Run `docker compose up` locally |
