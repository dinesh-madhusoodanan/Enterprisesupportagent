# Enterprise Support AI Agent: Design

Version 1.0, 2026-12-19. Builds on [architecture.md](architecture.md) and follows the persona UX mocks (UX Mockups by Persona v1.1). The original mocks are in [ux/mocks](ux/mocks). Screenshots of the built screens, taken from the seeded demo, are in [ux/screenshots](ux/screenshots).

## 1. Design principles (from the mocks)

| Principle | How the build enforces it |
|---|---|
| **Show the proof** | Every technical claim carries a numbered citation chip that opens a version-stamped passage in the Evidence Rail. Uncited claims and unsupported commands become blocked steps, and Approve & Send stays disabled until they are resolved (client and server). |
| **Humans hold the gate** | The `HITL GATE ACTIVE` banner with a progress bar toward the lock is pinned on every `/console` page. Delivery without a human approval record is refused by the API below 95% over 200 reviews. |
| **Escalate loudly** | Sev-A, security and outage tickets get a red left border and a red header panel, skip standard troubleshooting, and escalate to ICM in one click. A watchdog escalates anything still pending after 4.5 minutes, inside the 5-minute SLO. |

Shared visual language: navy header (`#1b3358`), rounded pill buttons (`btn-primary` navy, `btn-success` green for "fix it" actions, `btn-danger` red for escalation), amber for blocked or hidden content, green for grounded or passing, red for Sev-A. Color is never the only signal: every status has an icon and a text label.

![Cross-surface flow](ux/mocks/0-cross-surface-flow.jpg)

## 2. Customer Support Portal

### Mock 1A: New case intake and in-browser secret redaction (`/support`)

| Mock | Built |
|---|---|
| ![Mock 1A](ux/mocks/1a-new-case-intake.jpg) | ![Built 1A](ux/screenshots/1a-customer-portal.jpg) |

* **Structured intake:** Product/Service, Summary/Symptom, Business Impact radio group (Single user → Sev C, Team/Dept → Sev B, Service down for everyone → Sev A fast path), impact text, region, description, and Logs/Error Text/Configuration.
* **Redaction (R-1):** `lib/redaction.ts` masks passwords, API keys, client secrets, connection strings, JWTs, bearer tokens and private keys while typing. The logs box shows a preview with `HIDDEN: Connection String Secret` chips. An amber notice reads "SECRET REDACTED IN BROWSER (NEVER TRANSMITTED)" and links to rotate the secret in Entra ID / Key Vault. A final pass runs just before submit.
* **Submit Case Securely** is the only primary action. The sidebar shows Active Service Health (only approved, brand-checked incident statements), the customer's open cases, and "How Support Protects You".

### Mock 1B: Case status and approved resolution (`/support/ticket/:id`)

| Mock | Built |
|---|---|
| ![Mock 1B](ux/mocks/1b-case-status-resolution.jpg) | ![Built 1B](ux/screenshots/1b-customer-resolution.jpg) |

* Service Health Advisory banner at the top: red with the approved incident statement when one applies, otherwise green "No active Microsoft 365 outages affect this case".
* Header `CASE CRM-…` + title, and the "Prepared with AI & Specialist Reviewed" badge when the tenant's AI disclosure toggle is on (Q-4).
* Five-step stepper: Received → Diagnosed → Under Specialist Review → Your Turn → Resolved. While under review the page states the expected wait (R-8, Q-7).
* Approved Resolution with the four numbered sections and the Turn-2 checklist as checkboxes; "Reviewed by a Microsoft Support Specialist (Turn N)" with no reviewer name (D-5).
* Right rail: HITL Review State and Verified Documentation Links (title, repo, CC-BY-4.0, rev).
* Sticky outcome bar: "Did these steps resolve your issue?" with **This fixed it, close case** (green), **Still failing, reply with details** (opens a redacting reply box), **Talk to an engineer**.

## 3. Support Engineer Review Console

### Mock 2A: Review queue (`/console/queue`)

| Mock | Built |
|---|---|
| ![Mock 2A](ux/mocks/2a-review-queue.jpg) | ![Built 2A](ux/screenshots/2a-review-queue.jpg) |

* Title "Review Queue — Sorted by SLA Time Remaining", filter pills All Open (n) / Guardrail Flags (n) / Sev-A Suggested (n) with `aria-pressed`.
* Cards: severity-colored left border, `SEV A/B/C` pill with icon, `CASE • Tenant — "title"` as the link, meta line joined with `•` (product, tier, grounded claims, tone, secrets redacted, auto-reclassified, cluster size, cohort), a primary status chip, `SLA: Xm left`, and an action button (Review Draft →, Open & Escalate →, Review Turn 2 →, Re-run draft →).

### Mock 2B: Ticket review workspace (`/console/ticket/:id`)

| Mock | Built |
|---|---|
| ![Mock 2B](ux/mocks/2b-review-workspace.jpg) | ![Built 2B](ux/screenshots/2b-review-workspace.jpg) |

* **Left:** Context Synthesis, the amber "Missing Fields (Not Invented)" box, Ranked Hypotheses with "Primary • 95% conf" badges, and the Brand-Voice & Tone Eval card (three Likert scores, mean vs gate, rubric PASS/FAIL with reasons).
* **Center:** "4-Part Customer Draft (Turn N)" with header chips (Grounded g/t claims, N step blocked, Tone x • Rubric PASS). A blocked step shows in an amber panel: struck-through original command, the reason, a green "Grounded Alternative [Source n]" box, and **Use suggested step** / **Remove step**. The action bar explains "Approve & Send is disabled until: …" and offers Approve & Send, Edit Draft, Reject, Escalate to ICM, Re-run draft. An edited draft needs an edit reason, which feeds the accuracy census.
* **Right:** Evidence Rail with Citations / Metadata / Logs/Hist tabs (clicking any citation chip opens the Citations tab and highlights the passage) and Tenant Account History (region boundary, open tickets, open on this product, active incidents, recent closed cases).
* **Cohort label** in the header ("Cohort B"); for cohort A the draft starts collapsed behind "Show AI draft".
* **Sev-A:** a red panel replaces troubleshooting with the reclassification reason, the pre-filled Findings Summary and **Escalate to ICM**.

## 4. ICM Incident View (`/incident/:id`)

The mocks don't include this surface, so it follows the PRD (R-9) in the same visual language: a blast-radius region (ticket count, tenant count, region, error signal), a deployment correlation card (for example DEP-48213, about 140 minutes before first report), an escalation-latency check against the 5-minute SLO, the Unified Customer Statement editor (**Run brand check** must PASS before **Approve Statement** is enabled; approval updates pending drafts only, never sent replies, per Q-5), and **Mark false escalation**, which needs contradicting evidence and returns tickets to the queue for a standard re-draft.

## 5. FDE Tenant Deployment Workspace

### Mock 3 (`/fde/tenant/:id`)

| Mock | Built |
|---|---|
| ![Mock 3](ux/mocks/3-fde-workspace.jpg) | ![Built 3](ux/screenshots/3-fde-workspace.jpg) |

* Header "FDE Deployment Workspace • Tenant: Contoso (Region Boundary: EU-West Isolated)" and an "Autonomy: 100% HITL Locked" pill.
* Rollout stepper: Ticket Feed → Grounding → Guardrails → Prove Accuracy → Per-Type Autonomy (LOCKED).
* Five tiles: Replay Accuracy (with SLO breach marker), Approved w/o Edit (live census for this tenant), Groundedness, Guardrail Leaks, Sev-A Recall (6 / 6).
* Status line "Contoso is 4 pts below the 95% global accuracy lock", a disabled **Request Autonomy Step-Up**, and **Run 200-Ticket Replay**.
* Accuracy by Product bars, plus the amber "Edit Hotspot Detected: Intune (4 in 10 drafts edited)" card with **Add Source & Rerun** (jumps to the runbook upload with the product preset) and **File Doc Gap**.
* Grounding Sources grouped into global Microsoft Learn and tenant runbooks, each with Rev and "Synced/Indexed" + chunk count, and **+ Upload Runbook**.
* Layered Tenant Guardrails: an Immutable Global Redlines box, then POLICY-n cards with an ACTIVE chip, the pattern and what enforces it, plus **Test Policy Against Replay Set** and **Add policy**.

## 6. Quality Analytics (`/console/analytics`)

Not in the mocks, so it follows R-12: KPI tiles (rolling accuracy, approval without edit, guardrail leaks, escalation precision/recall, draft p95/p99, tone mean and rubric fail rate, handle time, $/ticket), a cohort comparison table for A/B/C, the four alert rules with their current state, and a link to the Grafana dashboard on port 3001.

## 7. State matrix

| Surface | Loading | Empty | Error | Blocked / special |
|---|---|---|---|---|
| Intake | n/a | n/a | inline error banner, form keeps its values | secret detected → amber notice, masked chips |
| Case status | skeleton "Analyzing case details..." | n/a | banner with Retry | Under Specialist Review with expected wait; Your Turn outcome bar; Resolved |
| Queue | skeleton | "Queue clear" / "No tickets match this filter" | banner with Retry | Sev-A cards red, guardrail cards amber |
| Workspace | skeleton | "Select a ticket" | banner; failed draft names the failed stage with Retry | blocked steps, tone FAIL, Sev-A panel |
| Incident | skeleton | "No active Sev-A incidents" | banner | Approve Statement disabled until brand check PASS |
| FDE | skeleton | "No edit hotspots" | banner | step-up disabled with the reason |

## 8. Accessibility (WCAG 2.1 AA)

* Every form field has a visible `<label>`. Radio groups use `fieldset`/`legend`. Filters use `aria-pressed`, tabs use `role="tab"`/`aria-selected`, and the stepper uses `aria-current="step"`.
* Status changes are announced (`role="status"` and `role="alert"`). Severity is icon + text, not color only. Decorative icons are `aria-hidden`.
* Visible focus ring on every interactive element (`focus-visible` utility). Contrast on navy, amber and green surfaces uses the 800–950 text shades.
* The Playwright specs drive the UI through accessible names (roles and labels), so a broken label fails the build.

## 9. Agent design details

### 9.1 Draft contract (D-3 4-part structure, R-4)

```json
{
  "acknowledgment": "business impact in sentences 1-2",
  "assessment": "cause with [n] citations",
  "steps": [{"id": "s1", "text": "…`Cmdlet -Param`…", "citations": [4]}],
  "verification": "how to confirm + what to send if it persists",
  "turn2_checklist": ["Full NDR text", "Message trace for one failed message"]
}
```

The live provider enforces this through structured JSON output; the offline composer produces the same shape from retrieved passages.

### 9.2 Guardrail decision

```mermaid
flowchart TD
  S[Draft step] --> C{Cmdlet + params found in a retrieved passage?}
  C -- no --> B[Blocked: unsupported command]
  C -- yes --> K{Has citation?}
  K -- no --> B2[Blocked: uncited claim]
  K -- yes --> R{Global redline or tenant pattern hit?}
  R -- yes --> B3[Blocked: policy]
  R -- no --> OK[Pass]
  B & B2 & B3 --> A[Find grounded alternative: best sentence from cited passages, numbered steps preferred]
```

### 9.3 Severity and escalation

Sev-A when any of these holds (`severity.py`): the customer chose "Service down for everyone"; failure language plus multi-user scope ("nobody in our EU offices"); or a security signal. Sev-A skips RAG drafting, writes a Findings Summary, and waits for one-click escalation or the watchdog. On escalation, `incidents.py` clusters tickets with the same signal in the same region inside 24 h into one incident.

### 9.4 Accuracy census

`accurate = approve unchanged OR (edit AND similarity ≥ 0.90)`. Rolling over all reviews; lock at ≥ 95% with ≥ 200 reviews. Per-type and per-tenant census use the same formula.

## 10. Decisions

| ID | Decision | Where it shows up |
|---|---|---|
| D-1 | Non-Azure custom RAG | `rag.py`, `llm_gateway.py`; no managed Azure AI SDKs in `pyproject.toml` |
| D-2 | 100% HITL until 95%, then per-type autonomy | `hitl.deliver`, gate banner, FDE step-up |
| D-3 | Four persona surfaces, fixed 4-part reply | routes above; `DRAFT_SCHEMA` |
| D-4 | Mandatory tone evaluator | `tone.py`, Approve & Send blocker |
| D-5 | No reviewer PII on `/support/*` | `customer_response` allow-list, e2e DOM check |
| D-6 | PostgreSQL + pgvector | `docker-compose.yml`, `Chunk.embedding` |

Defaults taken for open questions: Q-1 async turn-based portal; Q-2 hard block below 4.0 or rubric FAIL (`TONE_THRESHOLD`); Q-3 similarity ≥ 0.90; Q-4 per-tenant AI disclosure toggle, default on; Q-5 statement edits refresh pending drafts only.
