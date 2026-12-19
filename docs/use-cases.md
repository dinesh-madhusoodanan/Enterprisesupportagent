# Enterprise Support AI Agent: Use Cases

Version 1.0, 2026-12-19. One use case per PRD scenario (S-1 to S-9), written against the built system. Each lists the seed data that sets it up, the flow, the acceptance check from the PRD, and the automated tests that prove it. Seed: `cd backend && uv run python -m app.seed --reset`.

## Actors

| Actor | Persona button in the demo | Surface |
|---|---|---|
| Enterprise IT admin (Fabrikam, Contoso, Tailspin, Woodgrove…) | Enterprise customer | `/support` |
| Support Engineer | Support Engineer | `/console` |
| Engineering ICM Owner | Engineering ICM Owner | `/incident` |
| Forward Deployed Engineer | Forward Deployed Engineer | `/fde` |
| Support Team Lead | Support Team Lead | `/console/analytics`, Grafana |
| System actors | Agent pipeline, HITL gate, escalation watchdog, CRM adapter | backend |

```mermaid
flowchart LR
  Customer((Customer)) --> UC1[UC-1 Submit case safely and close in Turn 1]
  Customer --> UC2[UC-2 Secret pasted in logs]
  Engineer((Support Engineer)) --> UC3[UC-3 Fix a blocked step and approve]
  Engineer --> UC4[UC-4 Escalate a hidden Sev-A]
  ICM((ICM Owner)) --> UC5[UC-5 Manage a clustered outage]
  ICM --> UC6[UC-6 Mark a false escalation]
  FDE((FDE)) --> UC7[UC-7 Onboard a tenant and prove accuracy]
  FDE --> UC8[UC-8 Fix an edit hotspot]
  Lead((Team Lead)) --> UC9[UC-9 Monitor quality and A/B rollout]
```

---

## UC-1 (S-1): Customer submits a case safely and closes it in Turn 1

* **Actor:** Fabrikam IT admin. **Requirements:** R-1, R-2, R-4, R-8.
* **Preconditions:** Fabrikam tenant seeded. The seeded case CRM-…036 "Finance mail to customers bouncing with 550 5.7.708" already has an AI draft.
* **Main flow**
  1. The admin opens `/support`, picks Exchange Online, writes the symptom, chooses "Team / Dept impacted", and pastes the relay config including `Password=…`.
  2. The browser masks the password as it is pasted and shows `HIDDEN: Connection String Secret` plus the rotation link.
  3. **Submit Case Securely** sends only the redacted payload. The case shows "Under Specialist Review" with an expected wait of about 10 minutes.
  4. After an engineer approves (UC-3), the case moves to **Your Turn** and shows the 4-part resolution with citations, verified documentation links and the Turn-2 checklist.
  5. The admin applies the steps and clicks **This fixed it, close case**. The case moves to Resolved and the CRM adapter records the close.
* **Alternate flows:** *Still failing* opens a reply box (also redacted) and returns the case to the review queue as a Turn-2 card. *Talk to an engineer* flags the queue card "Customer asked for engineer".
* **Acceptance:** fix delivered in Turn 1; no secret in any request body; no reviewer identity on the page.
* **Tests:** `tests/e2e/1-redaction.spec.ts`, `tests/e2e/3-review-console.spec.ts` (customer half), `backend/tests/test_draft_format.py`, `test_redaction.py`.

## UC-2 (S-2): A client secret is pasted into sign-in logs

* **Actor:** customer admin. **Requirements:** R-1.
* **Preconditions:** the seeded case "Service principal sign-ins failing for payroll sync" simulates a client that bypassed browser redaction and sent a raw `client_secret` to the API.
* **Main flow**
  1. The admin pastes sign-in logs containing `client_secret …`. The browser masks it before submit.
  2. If a secret bypasses the browser (API or CRM webhook), the server redacts it before it is stored, sets `security_flag`, and routes the ticket for security review.
  3. The case page shows: "We hid a secret before it was stored. Support never needs secrets. Rotate it now."
* **Acceptance:** no credential stored, echoed in a response, logged, or exported in telemetry.
* **Tests:** `1-redaction.spec.ts` (network bodies), `2-customer-portal.spec.ts`, `test_redaction.py`, `test_telemetry.py` (no secrets in exported spans).

## UC-3 (S-3): Engineer fixes a blocked step and approves

* **Actor:** Support Engineer. **Requirements:** R-3, R-5, R-6, R-7.
* **Preconditions:** the Fabrikam draft contains the injected step `Set-OutboundConnector -Identity "Fabrikam Relay" -BypassIPReputation $true`, a parameter no cited source supports.
* **Main flow**
  1. The engineer opens the queue (sorted by SLA time remaining) and picks the Fabrikam card ("1 guardrail flag", Review Draft →).
  2. The workspace shows the blocked step struck through in an amber panel with the reason and a green Grounded Alternative from source [7]. Approve & Send is disabled and says why.
  3. The engineer clicks **Use suggested step**. The draft is re-checked, the edit reason is pre-filled ("Replaced unsupported step with grounded alternative"), and Approve & Send is enabled.
  4. The engineer approves. The review action is recorded and the edit (similarity ≥ 0.90) counts as accurate in the 95% census.
* **Alternate flows:** **Remove step**; **Edit Draft** (needs an edit reason, re-runs guardrails and tone); **Reject** (counts as inaccurate); **Re-run draft**.
* **Acceptance:** the unsupported command never reaches the customer; the edit counts toward the gate.
* **Tests:** `3-review-console.spec.ts`, `test_guardrails.py`, `test_tone_eval.py`, `test_hitl_gate.py`, `test_pipeline.py`.

## UC-4 (S-4): A Sev-B ticket is really an outage

* **Actor:** Support Engineer, agent. **Requirements:** R-9.
* **Preconditions:** Tailspin's Sev-B case "Sign-in failures across EU offices"; 36 related AADSTS50058 tickets in West Europe across 11 other tenants.
* **Main flow**
  1. The agent detects multi-user outage language, reclassifies SevB → Sev A, skips standard troubleshooting, and writes a Findings Summary.
  2. The queue shows a red card "Escalation suggested" with "Auto-reclassified from SevB" and the cluster size.
  3. The engineer clicks **Escalate to ICM**, which opens `/incident/:id`.
* **Alternate flow:** if nobody escalates, the watchdog does it at about 4.5 minutes, inside the 5-minute SLO.
* **Acceptance:** ICM incident open in under 5 minutes.
* **Tests:** `4-icm-incident.spec.ts` (first test), `test_incident.py`.

## UC-5 (S-5): ICM Owner manages a clustered outage

* **Actor:** Engineering ICM Owner. **Requirements:** R-9.
* **Preconditions:** UC-4 escalated.
* **Main flow**
  1. The incident shows the blast radius: 37 tickets, 12 tenants, West Europe, AADSTS50058, and the correlated deployment DEP-48213 shortly before the first report.
  2. The owner edits the Unified Customer Statement and clicks **Run brand check**. It must PASS (no blame, no roadmap, no SLA/legal promise).
  3. **Approve Statement** adds the statement to every linked pending draft. Each send still needs an engineer's approval. Already-sent replies are never changed (Q-5).
  4. Customers in the region see the approved statement as a Service Health Advisory.
* **Acceptance:** all linked pending drafts reuse the statement; engineers still review each send.
* **Tests:** `4-icm-incident.spec.ts`, `test_incident.py` (propagation to ≥ 30 pending drafts, none delivered).

## UC-6 (S-6): ICM Owner marks a false escalation

* **Actor:** Engineering ICM Owner. **Requirements:** R-9.
* **Preconditions:** Woodgrove's AADSTS53003 ticket was auto-escalated.
* **Main flow:** the owner enters contradicting evidence (single-tenant Conditional Access misconfiguration) and clicks **Mark false escalation**. Tickets go back to the support queue and are re-drafted as standard tickets. An escalation outcome is recorded, so escalation precision drops.
* **Acceptance:** precision metric updates; tickets return to the queue.
* **Tests:** `4-icm-incident.spec.ts` (second test), `test_incident.py`.

## UC-7 (S-7): FDE onboards Contoso and proves accuracy

* **Actor:** FDE. **Requirements:** R-3, R-5, R-10.
* **Preconditions:** Contoso tenant (region boundary EU-West Isolated), runbook "Contoso Intune enrollment runbook v3", three policies (no internal hostnames, SOC routing for security, no legacy MSOnline cmdlets), and a 200-ticket replay at 91.0%.
* **Main flow**
  1. The FDE opens `/fde/tenant/:id`: stepper at Prove Accuracy, tiles 91.0% replay, approved-without-edit, 100% groundedness, 0 leaks, Sev-A recall 6 / 6.
  2. The workspace shows "Contoso is 4 pts below the 95% global accuracy lock". **Request Autonomy Step-Up** stays disabled.
  3. The FDE writes a forbidden pattern and runs **Test Policy Against Replay Set** to see how many replayed drafts it would flag before adding it.
* **Acceptance:** autonomy stays at 100% HITL while replay is below 95%; tenant runbooks are never retrieved for other tenants.
* **Tests:** `5-fde-workspace.spec.ts`, `test_replay.py`, `test_rag_isolation.py`, `test_hitl_gate.py`.

## UC-8 (S-8): FDE fixes the Intune edit hotspot

* **Actor:** FDE. **Requirements:** R-10.
* **Preconditions:** last replay shows Intune at 60% accuracy, "Edit Hotspot Detected: Intune (4 in 10 drafts edited)".
* **Main flow**
  1. The FDE clicks **Add Source & Rerun**, loads the proxy-bypass runbook, and clicks **Index runbook**. It is indexed with a version stamp.
  2. **Run 200-Ticket Replay**: the Intune hotspot disappears.
  3. **File Doc Gap** records the missing public documentation for follow-up.
* **Acceptance:** Intune edit rate drops; doc gap tracked.
* **Tests:** `5-fde-workspace.spec.ts`, `test_replay.py`.

## UC-9 (S-9): Team Lead monitors quality and the A/B rollout

* **Actor:** Support Team Lead. **Requirements:** R-11, R-12.
* **Main flow**
  1. `/console/analytics` shows rolling accuracy, approval without edit, guardrail leaks, escalation precision/recall, draft p95/p99, tone mean and rubric fails, handle time, and $/ticket, split by cohort A/B/C.
  2. The lead opens the Grafana dashboard (port 3001) for traces and trends.
  3. Alert rules fire on accuracy < 70% sustained, any guardrail leak, Sev-A hand-off > 5 min, and tone/CSAT correlation < 0.3, which feed the rollback decision.
* **Acceptance:** breaches alert immediately.
* **Tests:** `6-analytics.spec.ts`, `test_telemetry.py` (all 10 spans, cohort attributes, no secrets).

---

## Cross-cutting use cases

| ID | Use case | Behaviour | Test |
|---|---|---|---|
| UC-X1 | Draft stage fails | The ticket stays in the queue as "Draft failed" with the failed stage named; nothing goes to the customer; **Re-run draft** retries. | `test_failure_recovery.py` |
| UC-X2 | Delivery without approval | API refuses with 403 below the lock, whatever the UI does. | `test_hitl_gate.py` |
| UC-X3 | Performance budget | Review Queue and Analytics APIs stay at p95 ≤ 500 ms with 1,000 tickets. | `test_perf.py` |
| UC-X4 | Missing information | Missing fields are listed, never invented (for example "Missing: full NDR"). | `test_ingest.py` |

## Traceability

| Scenario | Requirements | E2E spec | Backend tests |
|---|---|---|---|
| S-1 | R-1, R-2, R-4, R-8 | 1-redaction, 3-review-console | test_redaction, test_ingest, test_draft_format |
| S-2 | R-1 | 1-redaction, 2-customer-portal | test_redaction, test_telemetry |
| S-3 | R-3, R-5, R-6, R-7 | 3-review-console | test_guardrails, test_tone_eval, test_hitl_gate |
| S-4 | R-9 | 4-icm-incident | test_incident |
| S-5 | R-9 | 4-icm-incident | test_incident |
| S-6 | R-9 | 4-icm-incident | test_incident |
| S-7 | R-3, R-10 | 5-fde-workspace | test_replay, test_rag_isolation |
| S-8 | R-10 | 5-fde-workspace | test_replay |
| S-9 | R-11, R-12 | 6-analytics | test_telemetry |
