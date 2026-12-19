<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Microsoft Enterprise Support AI Agent: PRD</strong></p>
<p>Complete 4-Persona Enterprise AI Support Specification with OpenTelemetry &amp; Grafana Observability</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

| **Owner**         | Dinesh Madhusoodanan (@dinesh)     | **Status**     | Ready to build              |
|-------------------|------------------------------------|----------------|-----------------------------|
| **Version, date** | 1.1, 2026-12-18                    | **Depth**      | Full (Praxis PRD Spec)      |
| **Built with**    | Praxis (6-agent SDLC orchestrator) | **Repository** | Greenfield (repo_ref: null) |

**1. Summary** **CORE**

<table>
<colgroup>
<col style="width: 50%" />
<col style="width: 50%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>One sentence</strong></th>
<th>A non-Azure, grounded AI support web application with OpenTelemetry observability and a Grafana + in-app quality dashboard that serves Enterprise Customers, Support Engineers, Engineering ICM Owners, and Forward Deployed Engineers to close enterprise support cases in 1–2 turns under a 100% human-review gate until 95% global accuracy.</th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><strong>Demo script</strong></td>
<td><p><strong>1.</strong> Open /support as a Fabrikam IT admin, paste an Exchange bounce error (550 5.7.708) containing a connection string, and observe the browser mask the secret before submit with an inline rotation link.</p>
<p><strong>2.</strong> Submit the case and verify /support/ticket/:id displays Under Specialist Review with an expected wait time and zero reviewer PII.</p>
<p><strong>3.</strong> Open /console/queue as a Support Engineer, see the persistent 'Human approval required on every response' banner (88.4% over 146 reviews, target 95% / 200), and open the ticket.</p>
<p><strong>4.</strong> Inspect the 4-part draft (Acknowledgment, Assessment, Recommended steps, Verification and next), numbered citation chips, tone score (&gt;=4.0/5, rubric PASS), and an amber blocked step flagging an unsupported PowerShell parameter with Approve &amp; Send disabled.</p>
<p><strong>5.</strong> Click Use suggested step, verify Approve &amp; Send enables, click Approve &amp; Send, and confirm the customer portal updates with the 4-part fix and the two Turn-2 diagnostic items; click 'This fixed it, close case' to close in Turn 1.</p>
<p><strong>6.</strong> Open a Sev-B ticket stating 'nobody in our EU offices can sign in', confirm the agent reclassifies it to Sev-A and pre-fills the findings summary, click Escalate to ICM, and verify /incident/:id opens with clustered blast radius (37 tickets, 12 tenants, West Europe, AADSTS50058) and a brand-checked unified customer statement.</p>
<p><strong>7.</strong> Open /fde/tenant/:id for Contoso, view the 200-ticket replay accuracy (91.0% vs 95% lock, Request Autonomy Step-Up disabled), inspect the Intune edit hotspot, and run Test Policy Against Replay Set.</p>
<p><strong>8.</strong> Open /console/analytics and the provisioned Grafana dashboard (localhost:3001) to verify live OpenTelemetry spans (ticket.ingest through response.deliver), cohort tags, latency SLIs, tone scores, and 0 guardrail leaks.</p></td>
</tr>
</tbody>
</table>

**2. Problem and context**

| **User and situation** | Enterprise Customer IT admins waiting for actionable fixes during service disruptions; Tier 1/2 Support Engineers diagnosing tickets manually under SLA timers; Engineering ICM Owners triaging Sev-A/security escalations; Forward Deployed Engineers (FDEs) deploying and tuning tenant-specific grounding and policies.                                                                                                                                                     |
|------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Today**              | Engineers manually stitch together ticket metadata, logs, config, and tenant history, hunt through Microsoft documentation, verify commands by hand, and rewrite replies for tone. Tickets take multiple turns (baseline ~55% 1–2 turn resolution, ~15% 7-day reopen rate), creating SLA breach risk, engineer toil, and brand/legal exposure when unverified commands or off-brand tone reach customers.                                                                      |
| **Why now**            | Customer-facing AI support requires strict zero-hallucination, brand-voice, and data-residency guarantees before any response can be sent autonomously. A 100% human-in-the-loop (HITL) gate paired with census accuracy tracking and telemetry is required to safely earn per-ticket-type autonomy.                                                                                                                                                                           |
| **What exists**        | Greenfield application. Must integrate with existing enterprise CRM/ticketing systems (e.g., Dynamics/DFM) as the System of Record via API rather than replacing them. Grounding draws from public CC-BY-4.0 Microsoft doc repositories (MicrosoftDocs/azure-docs, MicrosoftDocs/microsoft-365-docs, MicrosoftDocs/SupportArticles-docs) plus tenant-private runbooks. Author overruled managed Azure AI Foundry/Search in favor of a non-Azure, fully custom RAG stack (D-1). |

**3. Goals and success measures** **CORE**

| **Goal (outcome for the user)**                               | **Measure (a number, and how it is observed)**                                                                                                                                       | **Checked**                                                      |
|---------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| **Close enterprise tickets in 1–2 turns**                     | First-or-second-contact resolution rate \>=90% (baseline ~55%); 7-day reopen rate \<=8% (baseline ~15%), measured from CRM ticket close + turn count                                 | After launch                                                     |
| **Deliver customer responses within bounded review latency**  | Customer-visible time-to-first-approved-response p95 \<=10 min under HITL (\<=60 s post-autonomy); draft generation latency p95 \<=60 s, p99 \<=120 s via OpenTelemetry span metrics | In this build (draft latency) / After launch (HITL wait)         |
| **Reach auditable accuracy before enabling autonomy**         | Census approval-without-edit (or \>=90% text similarity) \>=95% globally over \>=200 reviews, then \>=95% per ticket type; groundedness/faithfulness pass rate \>=98%                | In this build (replay eval) / After launch (live census)         |
| **Eliminate hallucinated commands and brand/legal leaks**     | 0 customer-delivered responses containing fabricated commands, KB links, or SLA/legal commitments; 100% of guardrail-flagged steps blocked pre-approval                              | In this build (automated suite) / After launch (audit log)       |
| **Enforce enterprise brand voice on every reply**             | Model-based tone evaluator mean \>=4.0/5 across clarity, tone, and helpfulness + 0% enterprise-polish rubric failures at approval; quarterly CSAT correlation \>=0.6                 | In this build (evaluator gate) / After launch (CSAT calibration) |
| **Route Sev-A, security, and outage incidents rapidly**       | Detection-to-ICM hand-off \<=5 min; Sev-A/security recall \>=95%; false-escalation rate \<=20%                                                                                       | In this build (S-4, S-5, S-6) / After launch (ICM telemetry)     |
| **Reduce Support Engineer diagnostic toil**                   | Average review + handle time reduced by 30%; manual doc-search actions reduced by 60% in A/B Cohort B vs Cohort A                                                                    | After launch                                                     |
| **Full end-to-end observability across pipeline and cohorts** | 100% of ticket lifecycles emit all 10 OpenTelemetry spans with ticket_id, tenant_id, and cohort attributes and render in Grafana + /console/analytics with zero logged secrets       | In this build                                                    |

**4. Users and scenarios**

| **ID**  | **When (situation)**                                                                                       | **I want to (action)**                                                                                                      | **So that (outcome)**                                                                    |
|---------|------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| **S-1** | (Customer) Fabrikam's finance team gets 550 5.7.708 bounces and pastes a connection string into the portal | submit the case safely, receive a cited 4-part fix with Turn-2 diagnostic items, and click 'This fixed it, close case'      | service is restored in Turn 1 without exposing secrets                                   |
| **S-2** | (Customer) An admin pastes sign-in logs containing a client secret                                         | have the browser block the secret before submit, show a rotation link, and route the case to security                       | no credential is stored, echoed, or logged                                               |
| **S-3** | (Support Engineer) An AI draft includes a PowerShell parameter not supported by any cited doc              | see the step blocked in an amber panel with a grounded alternative, swap it, log the edit reason, and approve               | a verified reply reaches the customer and the edit counts toward the 95% gate            |
| **S-4** | (Support Engineer) A Sev-B ticket reports 'nobody in our EU offices can sign in'                           | have the agent reclassify it as a Sev-A outage, skip standard troubleshooting, pre-fill findings, and escalate in one click | an ICM incident opens in under 5 minutes                                                 |
| **S-5** | (ICM Owner) 37 tickets across 12 tenants report AADSTS50058 sign-in failures in West Europe                | view the clustered blast radius, deployment correlation, and approve one brand-checked customer statement                   | all 37 linked drafts reuse the approved statement while engineers still review each send |
| **S-6** | (ICM Owner) An escalated ticket turns out to be a single tenant's Conditional Access misconfiguration      | review contradicting evidence, mark it a false escalation with a note, and return it to support                             | escalation precision metrics update accurately                                           |
| **S-7** | (FDE) Contoso onboards with private Intune runbooks and a policy never to name internal hostnames          | index version-stamped runbooks, layer the tenant redline, and replay 200 historical tickets                                 | autonomy stays locked at 100% HITL when replay scores 91% (\<95%)                        |
| **S-8** | (FDE) Engineers edit 40% of Intune enrollment drafts                                                       | inspect the edit hotspot, add the missing proxy bypass doc, rerun replay evaluation, and file a doc gap                     | the Intune edit rate drops and the doc gap is tracked                                    |
| **S-9** | (Support Team Lead) Monitoring queue quality and A/B rollout across Cohorts A/B/C                          | open /console/analytics and Grafana to inspect rolling accuracy, handle time, tone scores, escalation recall, and \$/ticket | threshold breaches trigger immediate alerts and rollback decisions                       |

**5. Scope** **CORE**

| **In this build**                                                                                                                                                                                                                                                                                                                      | **Later (deferred on purpose)**                                                                                                       | **Never (out by decision)**                                                                                                                        |
|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| **Customer Support Portal (/support, /support/ticket/:id):** new case form, client-side secret redaction, honest Under Specialist Review state, 4-part resolution view, Turn-2 checklist, service health advisory, one-click close/reply/escalate.                                                                                     | Do not build live telemetry/diagnostic log streaming from customer Azure/M365 tenants; ingest only the submitted ticket payload.      | Do not enable autonomous customer-facing send before the global 95% accuracy lock, or for any ticket type that has not individually cleared 95%.   |
| **Support Engineer Review Console (/console/\*):** SSO login stub, SLA-sorted queue, persistent accuracy gate banner, context synthesis + missing fields, 1 primary + \<=2 secondary hypotheses, 4-part draft editor, citation chips + evidence rail, amber blocked-step panel, tone panel, HITL approve/edit/reject/escalate actions. | Do not build proactive outbound customer notifications for incident updates; display advisories inside the portal only.               | Do not build a replacement CRM or ticketing system of record; integrate via a CRM adapter API.                                                     |
| **Engineering ICM Incident View (/incident/:id):** red Sev-A header, blast radius summary, findings + deploy timeline, unified brand-checked customer statement propagation, linked tickets table with unlink, Mark false escalation.                                                                                                  | Do not build multi-language ticket ingestion or translation; enforce English-only in v1.                                              | Do not depend on managed Azure AI Foundry or Azure AI Search; use a non-Azure, fully custom RAG and evaluator stack.                               |
| **FDE Tenant Deployment Workspace (/fde/tenant/:id):** 5-stage rollout stepper, 200-ticket replay runner + accuracy gate card, per-product accuracy and edit hotspot view, global/tenant grounding source manager with version stamps, layered tenant guardrail editor + replay tester.                                                | Do not allow customer admins to edit tenant guardrails directly; restrict guardrail editing to FDEs in v1.                            | Do not fine-tune or train a custom base LLM in v1.                                                                                                 |
| **Custom RAG, Guardrail & Tone Engine:** hybrid retrieval (pgvector + BM25) over CC-BY-4.0 Microsoft doc repos + tenant runbooks, server-side faithfulness/zero-hallucination gate, brand/legal redlines, model-based 1–5 Likert + enterprise-polish rubric evaluator, global + per-type accuracy census.                              | Do not auto-update already-sent customer messages when an ICM owner edits an approved customer statement; update pending drafts only. | Do not add voice/telephony channels or live co-browsing/screen-share.                                                                              |
| **Telemetry, A/B Cohorts & Dashboards:** OpenTelemetry spans/metrics across all 10 pipeline stages, stable Cohort A/B/C assignment, in-app /console/analytics dashboard, and provisioned Grafana 13.4 dashboards + alert rules.                                                                                                        | Do not build custom BI export pipelines; expose metrics via OTLP/Prometheus and JSON APIs.                                            | Do not expose reviewer names/PII, internal notes, or cross-tenant data on the customer portal, and never log credentials/PII in traces or metrics. |

**6. Requirements** **CORE**

<table>
<colgroup>
<col style="width: 20%" />
<col style="width: 20%" />
<col style="width: 20%" />
<col style="width: 20%" />
<col style="width: 20%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>ID</strong></th>
<th><strong>Requirement</strong></th>
<th><strong>Priority</strong></th>
<th><strong>Acceptance criteria (EARS)</strong></th>
<th><strong>Check</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><strong>R-1</strong></td>
<td>Client-side &amp; server-side secret/PII redaction</td>
<td>Must</td>
<td><p>WHEN a customer enters text matching password, API key, client secret, or connection string patterns in /support THE SYSTEM SHALL mask the value in-browser before network transmission, display 'We hid a secret before it left your browser. Support never needs secrets.' with a rotation link, and transmit only the redacted payload.</p>
<p>IF a secret bypasses client filtering and reaches the API THEN THE SYSTEM SHALL reject/redact it server-side before persistence, never echo it in responses or logs, and route the ticket to security.</p></td>
<td>Automated: tests/e2e/redaction.spec.ts (S-1, S-2) + pytest tests/test_redaction.py. Network log asserts zero raw secrets.</td>
</tr>
<tr class="even">
<td><strong>R-2</strong></td>
<td>Ticket ingestion, context synthesis &amp; CRM adapter</td>
<td>Must</td>
<td>WHEN a ticket payload is submitted via portal or CRM webhook THE SYSTEM SHALL persist severity, product, enterprise_tier, and sla_window, surface related open tickets and active tenant incidents, and generate a context summary listing any missing fields without inventing values.</td>
<td>Automated: pytest tests/test_ingest.py. Fixture missing NDR outputs 'Missing: full NDR'.</td>
</tr>
<tr class="odd">
<td><strong>R-3</strong></td>
<td>Structured RCA &amp; version-stamped hybrid RAG</td>
<td>Must</td>
<td><p>WHEN a ticket is synthesized THE SYSTEM SHALL output 1 primary hypothesis and up to 2 secondary hypotheses with confidence scores, grounded exclusively in retrieved passages from azure-docs, microsoft-365-docs, SupportArticles-docs (with CC-BY-4.0 attribution), and the requesting tenant's private runbooks.</p>
<p>THE SYSTEM SHALL store repo name, document path, section, and commit/version stamp for every indexed chunk and isolate tenant-private chunks by tenant_id.</p></td>
<td>Automated: pytest tests/test_rag_isolation.py. Cross-tenant query returns 0 private chunks; every claim links to a versioned chunk.</td>
</tr>
<tr class="even">
<td><strong>R-4</strong></td>
<td>Fixed 4-part structured draft with Turn-2 checklist</td>
<td>Must</td>
<td>WHEN a resolution draft is generated THE SYSTEM SHALL format it into four ordered labeled sections (Acknowledgment, Assessment, Recommended steps, Verification and next), attach numbered citation chips to every technical claim, and list exact diagnostic items needed if the issue persists so Turn 2 closes the case.</td>
<td>Automated: pytest tests/test_draft_format.py. Schema validation asserts all 4 sections and Turn-2 checklist present.</td>
</tr>
<tr class="odd">
<td><strong>R-5</strong></td>
<td>Server-side zero-hallucination &amp; brand/legal guardrails</td>
<td>Must</td>
<td><p>WHEN a draft is generated THE SYSTEM SHALL run faithfulness verification (Ragas / LLM-judge) and brand/legal/tenant redline checks server-side.</p>
<p>IF any command, KB link, or claim lacks a supporting retrieved passage OR violates brand/legal/tenant rules (customer blame, roadmap speculation, SLA/billing/legal commitments, tenant forbidden patterns) THEN THE SYSTEM SHALL mark the step blocked, display it struck through in an amber panel with a grounded alternative, and disable Approve &amp; Send until resolved.</p></td>
<td>Automated: pytest tests/test_guardrails.py + tests/e2e/review-console.spec.ts (S-3). Unsupported PowerShell flag disables Approve &amp; Send.</td>
</tr>
<tr class="even">
<td><strong>R-6</strong></td>
<td>Model-based brand-voice &amp; tone evaluator</td>
<td>Must</td>
<td><p>WHEN a draft passes drafting THE SYSTEM SHALL score it 1–5 on clarity, tone, and helpfulness and evaluate the enterprise-polish rubric (no robotic filler; business impact acknowledged in sentences 1–2).</p>
<p>IF mean score &lt; 4.0 OR rubric is FAIL THEN THE SYSTEM SHALL flag and block the draft from approval until revised and re-scored.</p></td>
<td>Automated: pytest tests/test_tone_eval.py. Fixture with robotic filler or mean 3.6 blocks approval.</td>
</tr>
<tr class="odd">
<td><strong>R-7</strong></td>
<td>100% HITL gate &amp; 95% global -&gt; per-type autonomy lock</td>
<td>Must</td>
<td><p>WHILE global rolling accuracy is &lt; 95% (or total reviewed count &lt; 200) THE SYSTEM SHALL block all auto-send paths and require explicit human Approve &amp; Send before any reply appears on /support/ticket/:id.</p>
<p>WHEN a Support Engineer clicks Approve, Edit &amp; Approve (with mandatory edit reason), or Reject THE SYSTEM SHALL update global and per-ticket-type rolling accuracy metrics.</p>
<p>WHERE global accuracy is &gt;= 95% over &gt;= 200 reviews AND a specific ticket type clears &gt;= 95% THE SYSTEM SHALL permit FDE-requested autonomy step-up for that ticket type only.</p></td>
<td>Automated: pytest tests/test_hitl_gate.py. API rejects customer delivery without human approval record when accuracy &lt; 95%.</td>
</tr>
<tr class="even">
<td><strong>R-8</strong></td>
<td>Customer Support Portal UX &amp; HITL transparency</td>
<td>Must</td>
<td><p>WHILE a ticket reply is awaiting engineer approval THE SYSTEM SHALL render an Under Specialist Review status with expected wait time on /support/ticket/:id.</p>
<p>THE SYSTEM SHALL never display reviewer names, internal notes, or other tenants' data on /support/*.</p>
<p>WHEN an approved reply is delivered THE SYSTEM SHALL render the 4-part response, Service Health Advisory, and one-click actions (This fixed it, close case; Still failing, reply with details; Talk to an engineer).</p></td>
<td>Automated: tests/e2e/customer-portal.spec.ts (S-1). DOM assertion confirms no reviewer name/email rendered.</td>
</tr>
<tr class="odd">
<td><strong>R-9</strong></td>
<td>Sev-A / security / outage detection &amp; ICM Incident View</td>
<td>Must</td>
<td><p>WHEN a ticket is classified as Sev-A, security breach, or multi-user outage (or customer selects 'Service down for everyone') THE SYSTEM SHALL bypass standard troubleshooting, cluster related tickets by signal/region/error code, pre-fill a Findings Summary, and route to /incident/:id within &lt;= 5 min.</p>
<p>WHEN the ICM Owner approves a Unified Customer Statement THE SYSTEM SHALL run brand/legal checks on it and propagate it to all linked pending ticket drafts.</p>
<p>WHEN the ICM Owner clicks Mark false escalation with a note THE SYSTEM SHALL return the ticket to the support queue and decrement escalation precision.</p></td>
<td>Automated: tests/e2e/icm-incident.spec.ts (S-4, S-5, S-6). Verifies 37-ticket cluster, statement propagation, and false-escalation return.</td>
</tr>
<tr class="even">
<td><strong>R-10</strong></td>
<td>FDE Tenant Deployment Workspace &amp; replay engine</td>
<td>Must</td>
<td><p>WHEN an FDE uploads a tenant-private runbook or adds a tenant guardrail policy on /fde/tenant/:id THE SYSTEM SHALL index it with a version stamp, layer the policy over immutable global redlines, and allow replaying historical tickets (e.g., 200-ticket set) to compute accuracy, groundedness, guardrail leaks, Sev-A recall, and per-product edit hotspots.</p>
<p>WHILE replay or live accuracy is &lt; 95% THE SYSTEM SHALL keep Request Autonomy Step-Up disabled.</p></td>
<td>Automated: tests/e2e/fde-workspace.spec.ts (S-7, S-8). Contoso 91% replay keeps step-up button disabled.</td>
</tr>
<tr class="odd">
<td><strong>R-11</strong></td>
<td>OpenTelemetry instrumentation &amp; A/B cohort tracking</td>
<td>Must</td>
<td><p>THE SYSTEM SHALL emit OpenTelemetry trace spans (ticket.ingest, context.synthesize, rca.hypotheses, draft.generate, guardrail.check, tone.evaluate, grounding.cite, hitl.review, response.deliver, escalate.route) and metrics (draft latency, customer review wait, guardrail block rate, faithfulness pass rate, tone mean, approval-without-edit rate, escalation latency, handle time, $/ticket) tagged with ticket_id, tenant_id, and stable A/B cohort (A, B, or C).</p>
<p>THE SYSTEM SHALL scrub all PII and credentials before exporting telemetry.</p></td>
<td>Automated: pytest tests/test_telemetry.py. Asserts all 10 span names, cohort attributes, and zero secret strings in exported OTLP payloads.</td>
</tr>
<tr class="even">
<td><strong>R-12</strong></td>
<td>In-app Quality Analytics &amp; provisioned Grafana dashboard</td>
<td>Must</td>
<td><p>WHEN /console/analytics or Grafana (localhost:3001) loads THE SYSTEM SHALL display rolling global + per-ticket-type accuracy, approval-without-edit rate, guardrail leak count, escalation precision/recall, draft p95/p99 latency, tone mean + rubric fail rate, handle time, and $/ticket segmented by A/B cohort.</p>
<p>THE SYSTEM SHALL provision Grafana alert rules for: accuracy &lt; 70% sustained, guardrail leak &gt; 0, Sev-A hand-off &gt; 5 min, and tone/CSAT correlation &lt; 0.3.</p></td>
<td>Automated: tests/e2e/analytics.spec.ts + curl check against Grafana provisioning API verifying dashboard JSON and 4 alert rules loaded.</td>
</tr>
</tbody>
</table>

**7. Experience**

**Primary flow**

> **1. Customer submits case (/support):** Enters symptom, product, business impact, and logs. Browser masks any secrets inline before submit.
>
> **2. Portal confirms receipt (/support/ticket/:id):** Progress bar moves Received -\> Diagnosed -\> Under Specialist Review with expected wait time and any active Service Health Advisory.
>
> **3. Agent processes ticket (async worker):** Synthesizes context + missing fields, checks Sev-A/security triggers (branching to ICM if matched), runs hybrid RAG, drafts 4-part reply, runs faithfulness + brand/legal/tenant guardrails, and runs 1–5 tone + rubric evaluation.
>
> **4. Support Engineer reviews (/console/queue -\> /console/ticket/:id):** Sees persistent accuracy gate banner, opens highest-SLA card, inspects citations in evidence rail, resolves any amber blocked step, and clicks Approve & Send (or Edit Draft with reason / Escalate to ICM).
>
> **5. Customer receives resolution (/support/ticket/:id):** Sees the 4-part answer with source links and Turn-2 checklist, then clicks 'This fixed it, close case' (Turn 1 closure) or 'Still failing, reply with details'.
>
> **6. ICM Owner mitigates Sev-A (/incident/:id):** Reviews blast radius and deploy correlation, approves one brand-checked customer statement (propagated to linked drafts), or marks false escalation.
>
> **7. FDE tunes tenant (/fde/tenant/:id) & Lead monitors (/console/analytics + Grafana):** Inspects replay scores, edit hotspots, doc gaps, telemetry SLIs, and cohort performance.

**Design references, content & accessibility**

- **Design references:** Enterprise-Support-AI-Agent-UX-by-persona.docx (4-surface flow diagram and screen specifications for Review Console, Customer Portal, ICM Incident View, and FDE Workspace). Principles: Show the proof, Humans hold the gate, Escalate loudly.

- **Content and tone:** Calm, direct, executive-ready; acknowledges business impact in sentences 1–2; zero robotic filler. Fixed redaction notice: 'We hid a secret before it left your browser. Support never needs secrets.' Fixed customer status: 'Under Specialist Review' (never reveals reviewer name). Fixed internal gate banner: 'Human approval required on every response — Rolling accuracy: X.X% over N reviews (Lock: 95% over 200)'.

- **Accessibility:** WCAG 2.1 AA baseline across all four surfaces: full keyboard navigation, visible focus rings, ARIA labels on all inputs/status chips/modals, \>=4.5:1 text contrast, and non-color-only indicators for severity and guardrail flags.

**Screen and component states**

| **Screen / component**                     | **Empty**                                             | **Loading**                                         | **Error**                                             | **Success / Active**                                                         | **HITL Approval State**                                                                 |
|--------------------------------------------|-------------------------------------------------------|-----------------------------------------------------|-------------------------------------------------------|------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| **Customer Portal (/support/ticket/:id)**  | 'No open cases' + Open a new case CTA                 | Skeleton progress bar + 'Analyzing case details...' | Inline error banner + Retry; preserves form input     | 4-part resolution, citations, Turn-2 checklist, outcome buttons              | Under Specialist Review badge + expected wait time; no reviewer PII                     |
| **Review Queue (/console/queue)**          | 'Queue clear — no tickets awaiting review'            | Skeleton SLA cards                                  | API error banner + Retry                              | SLA-sorted cards with severity border and state chips                        | Persistent top accuracy gate banner (X.X% / 95%)                                        |
| **Ticket Workspace (/console/ticket/:id)** | 'Select a ticket from the queue'                      | Skeleton synthesis, draft, and evidence rail        | Banner showing failed stage (RAG/eval) + Re-run draft | 4-part draft, citation chips, tone score panel, evidence rail                | Approve & Send disabled while any guardrail/tone flag is open; amber blocked-step panel |
| **ICM Incident View (/incident/:id)**      | 'No active Sev-A incidents'                           | Skeleton blast radius & timeline                    | Banner + Retry load                                   | Red header, blast radius, findings, linked tickets table                     | Unified customer statement requires brand check PASS before Approve Statement enables   |
| **FDE Workspace (/fde/tenant/:id)**        | 'Connect a ticket feed and grounding source to begin' | Progress bar during replay run (N / 200 tickets)    | Replay/index failure reason + Retry                   | Rollout stepper, accuracy gate card, product edit hotspots, guardrail editor | Request Autonomy Step-Up disabled until accuracy \>=95% over \>=200 reviews             |
| **Quality Analytics (/console/analytics)** | 'No review telemetry recorded yet'                    | Skeleton metric tiles and charts                    | Telemetry query error + Retry                         | KPI tiles, cohort comparison (A/B/C), breach highlights, link to Grafana     | Highlights lock progress and triggers red alert banners on SLO breaches                 |

**8. Data**

| **Entity**                      | **Key fields and types**                                                                                                                                                                                                           | **Rules**                                                                                                                                                 | **Source of truth**                              |
|---------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------|
| **Tenant**                      | id (UUID), name (text), region_boundary (text), ai_disclosure_enabled (bool), autonomy_unlocked_types (text\[\])                                                                                                                   | Strict row-level isolation by tenant_id; autonomy_unlocked_types empty until global 95% lock                                                              | Local PostgreSQL                                 |
| **Ticket**                      | id (UUID), crm_ticket_id (text), tenant_id (UUID), severity (SevA\|SevB\|SevC), product (text), tier (text), sla_due_at (timestamptz), cohort (A\|B\|C), status (enum), turn_count (int), raw_payload_redacted (jsonb)             | Never store unredacted secrets; cohort immutable once assigned                                                                                            | External CRM (via adapter); cached in PostgreSQL |
| **Draft**                       | id (UUID), ticket_id (UUID), version (int), synthesis (jsonb), missing_fields (text\[\]), hypotheses (jsonb), sections (jsonb), citations (jsonb), guardrail_flags (jsonb), tone_scores (jsonb), rubric_pass (bool), status (enum) | Exactly 1 primary + \<=2 secondary hypotheses; cannot transition to approved if any guardrail_flags unresolved or tone_mean \< 4.0 or rubric_pass = false | PostgreSQL                                       |
| **ReviewAction**                | id (UUID), draft_id (UUID), reviewer_id (UUID), action (approve\|edit\|reject\|escalate), edit_reason (text), text_similarity (float), handle_time_sec (int), created_at (timestamptz)                                             | edit_reason required when action = edit; immutable audit record feeding accuracy census                                                                   | PostgreSQL                                       |
| **Incident**                    | id (UUID), severity (text), region (text), common_signal (text), findings (jsonb), customer_statement (text), statement_approved (bool), next_update_at (timestamptz), false_escalation (bool), linked_ticket_ids (UUID\[\])       | customer_statement must pass brand/legal check before statement_approved = true                                                                           | PostgreSQL / ICM adapter                         |
| **GroundingSource & Chunk**     | source_id (UUID), tenant_id (UUID\|null), repo_or_name (text), version_stamp (text), license (text), chunk_id (UUID), section (text), content (text), embedding (vector(1536))                                                     | tenant_id = null means global public docs (CC-BY-4.0 attribution required); non-null chunks accessible only to matching tenant_id                         | PostgreSQL + pgvector                            |
| **TenantGuardrail & ReplayRun** | policy_id (UUID), tenant_id (UUID), rule_type (text), pattern_or_prompt (text), run_id (UUID), sample_size (int), accuracy_pct (float), groundedness_pct (float), leaks_count (int), edit_hotspots (jsonb)                         | Global redlines cannot be disabled by tenant policies                                                                                                     | PostgreSQL                                       |

- **Sample data:** Seed fixtures in fixtures/seed_scenarios.json covering all 8 scenarios (S-1 through S-8), including Fabrikam (550 5.7.708 + connection string), client-secret sign-in log, unsupported PowerShell parameter draft, 37 clustered West Europe AADSTS50058 tickets across 12 tenants, false-escalation Conditional Access ticket, and Contoso's 200-ticket Intune replay dataset (91.0% accuracy, 40% Intune edit hotspot).

- **Sensitivity and retention:** Enterprise tenant logs and ticket payloads are confidential. Raw secrets/credentials/PII are redacted pre-submit and never persisted or exported to OpenTelemetry. Tenant data stays strictly within the configured regional database boundary; audit logs and review telemetry are retained for 365 days (configurable per tenant).

**9. Technical approach and constraints** **CORE**

<table>
<colgroup>
<col style="width: 50%" />
<col style="width: 50%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Stack and versions</strong></th>
<th><p><strong>Frontend (4 surfaces):</strong> Next.js 16.5.2 (Active LTS, React 19, TypeScript, Tailwind CSS).</p>
<p><strong>Backend API &amp; Agent Workers:</strong> Python 3.12+, FastAPI 0.168.3 (native OpenTelemetry support), Pydantic v2, Celery/Redis or async worker queue.</p>
<p><strong>Database &amp; Hybrid Vector Store:</strong> PostgreSQL 16 + pgvector 0.8.7 (HNSW + full-text BM25 hybrid retrieval; patches CVE-2026-103484).</p>
<p><strong>Evaluators (Non-Azure):</strong> Open-source LLM-as-judge (Ragas faithfulness + custom 1–5 Likert &amp; enterprise-polish rubric prompt); optional local azure-ai-evaluation SDK adapter behind an interface.</p>
<p><strong>Observability &amp; Dashboards:</strong> OpenTelemetry Python SDK 1.46.2, OTel Collector, Prometheus, Tempo/Jaeger, and Grafana 13.4.0.</p>
<p><strong>Testing:</strong> Vitest 5.1.2, Playwright (E2E), Pytest.</p></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><strong>Architecture in five lines</strong></td>
<td><p><strong>1.</strong> Next.js 16.5.2 serves all four web surfaces (/support, /console, /incident, /fde) and runs client-side regex/entropy secret redaction before API calls.</p>
<p><strong>2.</strong> FastAPI 0.168.3 exposes REST/SSE endpoints for ticket ingestion, HITL review, ICM management, FDE replay, and analytics, enforcing tenant isolation and RBAC.</p>
<p><strong>3.</strong> An async agent worker runs the 7-stage pipeline (ingest -&gt; synthesize -&gt; Sev-A check -&gt; hybrid RAG -&gt; draft -&gt; guardrails -&gt; tone eval) against PostgreSQL + pgvector and a model-agnostic LLM gateway.</p>
<p><strong>4.</strong> A CRM/ICM adapter syncs ticket status with the external System of Record without duplicating SoR ownership.</p>
<p><strong>5.</strong> OpenTelemetry SDK 1.46.2 exports traces and metrics to an OTel Collector feeding Prometheus/Tempo and provisioned Grafana 13.4.0 dashboards + alert rules.</p></td>
</tr>
<tr class="even">
<td><strong>Integrations</strong></td>
<td>CRM/Ticketing API (Dynamics/DFM adapter; mockable local stub for dev/CI). LLM Provider Gateway (OpenAI-compatible / Anthropic / self-hosted vLLM endpoint via env vars; zero managed Azure AI Foundry dependency). Public Doc Sync (Git sparse-checkout / webhook for MicrosoftDocs/azure-docs, microsoft-365-docs, SupportArticles-docs). SSO (OIDC stub locally, enterprise IdP in deployment).</td>
</tr>
<tr class="odd">
<td><strong>Where it runs</strong></td>
<td>Local development via docker compose up (Next.js, FastAPI, Worker, PostgreSQL+pgvector, OTel Collector, Prometheus, Tempo, Grafana 13.4.0). Production deploys as stateless containers in any compliance-approved, region-pinned non-Azure cloud or VPC boundary.</td>
</tr>
<tr class="even">
<td><strong>Patterns to follow</strong></td>
<td>New API routes follow FastAPI typed router modules in backend/app/routers/; all LLM and evaluator calls route through backend/app/services/llm_gateway.py so token cost ($/ticket) and OTel spans are captured centrally.</td>
</tr>
<tr class="odd">
<td><strong>Dependencies</strong></td>
<td>Standard MIT/Apache-2.0 libraries in package.json and pyproject.toml may be added after approval. Managed Azure AI SDKs (azure-ai-projects, azure-search-documents) are strictly prohibited (D-1).</td>
</tr>
<tr class="even">
<td><strong>Git workflow</strong></td>
<td>One feature branch per milestone (milestone/m-0, milestone/m-1, ...). Commit only when all milestone checks pass. Separate reviewer session audits each milestone against PRD.md before merge.</td>
</tr>
<tr class="odd">
<td><strong>Do not change</strong></td>
<td>Locked decisions D-1 (non-Azure stack), D-2 (100% HITL until global 95% then per-type), D-3 (4-part response structure), D-4 (mandatory brand-voice evaluator), and immutable global brand/legal/security redlines.</td>
</tr>
</tbody>
</table>

**10. Quality bars**

| **Area**          | **Bar (a number or an observable)**                                                                                                                                                   | **Check**                                                                  |
|-------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| **Performance**   | Draft generation p95 \<=60 s, p99 \<=120 s; Review Queue and Analytics API p95 \<=500 ms at 1,000 tickets                                                                             | Load/timing test (pytest tests/test_perf.py) + Grafana latency panel       |
| **Security**      | 0 secrets in repo or logs; 100% of test credentials redacted client-side before network send; 0 cross-tenant chunk leaks                                                              | CI secret scan + tests/e2e/redaction.spec.ts + tests/test_rag_isolation.py |
| **Privacy**       | 0 reviewer PII fields (name, email, id) in /support/\* API responses or DOM; 0 PII attributes in OTel spans                                                                           | tests/e2e/customer-portal.spec.ts + tests/test_telemetry.py                |
| **Data safety**   | Failed draft/eval runs leave ticket in draft_failed state without corrupting CRM sync or leaking partial drafts to customers                                                          | pytest tests/test_failure_recovery.py                                      |
| **Cost**          | Token and evaluator spend tracked per ticket (\$/ticket metric); alert if rolling 24h mean exceeds configured budget cap (default \$0.50/ticket)                                      | Grafana cost panel + unit test on token accounting                         |
| **Observability** | 100% of processed tickets emit all 10 named OTel spans with ticket_id, tenant_id, and cohort; 4 Grafana alert rules active                                                            | tests/test_telemetry.py + Grafana provisioning check                       |
| **AI behavior**   | Faithfulness/groundedness \>=98% on seeded eval set; 100% of synthetic hallucinated commands blocked; 100% of Sev-A fixtures routed in \<=5 min; tone mean \>=4.0/5 on passing drafts | pnpm eval / pytest tests/evals/                                            |

**11. Boundaries for the agent** **CORE**

| **Always**                                                         | **Ask first**                                                     | **Never**                                                                    |
|--------------------------------------------------------------------|-------------------------------------------------------------------|------------------------------------------------------------------------------|
| Run all checks in Section 13 before reporting a milestone done.    | Adding a new external service or paid API.                        | Commit secrets, API keys, or read .env files into logs.                      |
| Stay strictly inside the current milestone scope.                  | Changing the PostgreSQL schema or public API contracts after M-1. | Introduce managed Azure AI Foundry or Azure AI Search dependencies.          |
| Add or update automated tests for every requirement and edge case. | Implementing anything listed under Later in Section 5.            | Bypass or weaken the 95% HITL gate or delete a failing test to make it pass. |
| Log every implementation decision and deviation in Section 15.     | Modifying a Stop open question default in Section 14.             | Build anything listed under Never in Section 5 or push directly to main.     |

- **When unsure:** Stop and ask if the choice affects tenant data residency, autonomy gating, cost, or an open question marked Stop. Otherwise choose the simplest option consistent with this PRD and log it in Section 15.

- **Unattended runs:** Max 25 turns or 45 minutes per milestone, push only to milestone/m-\<n\>, and require human + independent reviewer session approval before merging.

**12. Build plan** **CORE**

| **Milestone**   | **When it is done, a user can**                                                                                                                                                                         | **Covers**              | **Demo check**                                                                                                                                        | **Depends on** | **Status**  |
|-----------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|----------------|-------------|
| **M-0 (Spike)** | Verify the riskiest assumption: non-Azure hybrid RAG (pgvector 0.8.7) + open-source faithfulness & 1–5 tone evaluator achieve \>=98% groundedness and block synthetic hallucinations within \<=60 s p95 | Spike: R-3, R-5, R-6    | Run pytest tests/spike_rag_eval.py on 20 seeded tickets: p95 \<=60 s, 100% hallucinated commands blocked, tone evaluator returns Likert + rubric JSON | None           | Not started |
| **M-1**         | Submit a ticket on /support with client-side secret redaction, persist redacted payload + CRM stub sync, and view Under Specialist Review state                                                         | R-1, R-2, R-8 (partial) | Demo steps 1–2 pass; network inspector shows masked secret and zero reviewer PII                                                                      | M-0            | Not started |
| **M-2**         | Run full 7-stage agent pipeline (synthesis, hypotheses, version-stamped RAG, 4-part draft, zero-hallucination & brand guardrails, 1–5 tone evaluator)                                                   | R-3, R-4, R-5, R-6      | pytest tests/test_pipeline.py passes; unsupported PowerShell step is flagged blocked with grounded alternative                                        | M-1            | Not started |
| **M-3**         | Review, resolve blocked steps, edit with reason, and approve drafts in /console/\* under the 100% HITL gate, delivering the 4-part fix to /support/ticket/:id and closing in Turn 1                     | R-7, R-8                | Demo steps 3–5 pass end-to-end (S-1, S-2, S-3)                                                                                                        | M-2            | Not started |
| **M-4**         | Auto-detect Sev-A/security/outage tickets, cluster 37 tickets into /incident/:id, approve a unified customer statement, and mark false escalations                                                      | R-9                     | Demo step 6 passes (S-4, S-5, S-6); hand-off \<=5 min                                                                                                 | M-3            | Not started |
| **M-5**         | Onboard a tenant in /fde/tenant/:id, upload versioned private runbooks, layer tenant guardrails, run a 200-ticket replay, and inspect edit hotspots                                                     | R-10                    | Demo step 7 passes (S-7, S-8); Contoso 91% replay keeps autonomy step-up disabled                                                                     | M-3            | Not started |
| **M-6**         | Inspect full OpenTelemetry traces/metrics, A/B cohorts (A/B/C), /console/analytics, and provisioned Grafana 13.4.0 dashboards with 4 alert rules                                                        | R-11, R-12              | Demo step 8 passes; all 10 OTel spans visible, 4 Grafana alerts provisioned, zero secrets in telemetry                                                | M-4, M-5       | Not started |

**13. Verification and definition of done** **CORE**

| **Purpose**                    | **Command**                                                                            | **Expected result**                                                     |
|--------------------------------|----------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| **Install**                    | pnpm install && (cd backend && uv sync)                                                | Exits with code 0                                                       |
| **Run locally**                | docker compose up -d && pnpm dev                                                       | App at localhost:3000, API at localhost:8000, Grafana at localhost:3001 |
| **All tests**                  | pnpm test && (cd backend && uv run pytest)                                             | All unit, integration, and eval tests pass (exit code 0)                |
| **E2E scenarios (S-1 to S-8)** | pnpm playwright test                                                                   | All 8 persona scenario specs pass                                       |
| **One test file**              | pnpm vitest run \<file\>.test.ts / uv run pytest \<file\>.py                           | Target file passes                                                      |
| **Lint and typecheck**         | pnpm lint && pnpm tsc --noEmit && (cd backend && uv run ruff check . && uv run mypy .) | 0 errors                                                                |
| **Build**                      | pnpm build                                                                             | Exits with code 0                                                       |

- **Evidence to report:** Exact commands run and stdout/stderr output, screenshots of all four surfaces + Grafana dashboard, OTel trace export snippet showing all 10 spans, and a list of any deviations from this PRD.

**Definition of done**

- The 8-step demo script in Section 1 passes end to end.

- Every Must requirement (R-1 through R-12) passes its named check with evidence attached.

- Every command in the verification table exits cleanly.

- Nothing under Never or Do not change was touched.

- Sections 15 (Decision log) and 17 (Change log) are current.

- README.md documents install, local run (including Grafana/OTel), and test commands.

- An independent reviewer session that did not write the code has verified the build against PRD.md.

**14. Assumptions, open questions and risks**

| **ID**  | **Type**   | **Statement**                                                                                                                       | **If unresolved, the builder should**                                                                                                                                               | **Status**       |
|---------|------------|-------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------|
| **Q-1** | Question   | Customer chat delivery model (DEC-002): async turn-based portal with Under Specialist Review, live sync chat, or hybrid post-lock?  | Proceed with async turn-based pre-lock, graduating to hybrid instant delivery per autonomous ticket type post-lock.                                                                 | Open (defaulted) |
| **Q-2** | Question   | Brand-voice evaluator gate threshold (OUT-006): hard-block below 4.0/5 (+ rubric PASS), 4.5/5, or advisory only?                    | Proceed with hard-block below mean 4.0/5 or rubric FAIL; make threshold configurable via env var.                                                                                   | Open (defaulted) |
| **Q-3** | Assumption | Accuracy definition (ASM-002): draft approved unchanged or sent with \>=90% text similarity; global lock = 95% over \>=200 reviews. | Proceed using this formula and store both exact-approve and \>=90%-similarity metrics.                                                                                              | Open (defaulted) |
| **Q-4** | Question   | Should customers see 'prepared with AI assistance' on /support/ticket/:id?                                                          | Proceed by making the AI disclosure badge a per-tenant FDE boolean toggle (default true), while always hiding reviewer PII (R-8).                                                   | Open (defaulted) |
| **Q-5** | Question   | Can an ICM owner edit an approved customer statement after approval, and do linked drafts auto-update?                              | Proceed by allowing edits that refresh unapproved pending drafts only; never mutate already-sent customer replies.                                                                  | Open (defaulted) |
| **Q-6** | Risk       | Non-Azure stack creates a compliance/data-residency gap for enterprise tenant data (ASM-006).                                       | Stop before production deployment if target hosting VPC lacks compliance sign-off; in this build enforce strict tenant_id isolation, encryption, and zero external telemetry leaks. | Open (mitigated) |
| **Q-7** | Risk       | Customer-facing HITL wait causes portal abandonment (PAIN-008).                                                                     | Proceed with honest Under Specialist Review state + expected wait timer + p95 \<=10 min SLO tracking.                                                                               | Open (mitigated) |
| **Q-8** | Risk       | Hallucinated command leaks past guardrails to a customer (OUT-004).                                                                 | Proceed with server-side faithfulness gate, hard-disabled Approve & Send, 100% HITL pre-lock, and automatic rollback alert on any leak \> 0.                                        | Open (mitigated) |
| **Q-9** | Risk       | Tone evaluator scores do not correlate with human CSAT (ASM-009).                                                                   | Proceed with quarterly CSAT calibration metric in Grafana and alert if correlation \< 0.3 (fallback: advisory mode for score while keeping rubric hard-block).                      | Open (mitigated) |

**15. Decision log**

| **ID**  | **Date**   | **Decision**                                                                                                                                        | **Alternatives rejected**                                 | **Why**                                                                                                                                               |
|---------|------------|-----------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| **D-1** | 2026-12-18 | Build on a non-Azure, fully custom RAG and evaluator stack (Next.js 16.5.2, FastAPI 0.168.3, PostgreSQL + pgvector 0.8.7, open-source LLM-as-judge) | Managed Azure AI Foundry + Azure AI Search                | Author decision (DEC-001, Round 1 Q3) to avoid managed Azure platform lock-in.                                                                        |
| **D-2** | 2026-12-18 | Enforce 100% human review until global 95% accuracy, then per-ticket-type autonomy                                                                  | Per-type confidence gates day one; always-human forever   | Author decision (DEC-004, Round 1 Q2) to guarantee zero brand/legal exposure before autonomy.                                                         |
| **D-3** | 2026-12-18 | Expand from 2 web surfaces to 4 coordinated persona surfaces (Customer Portal, Review Console, ICM Incident View, FDE Workspace)                    | 2-surface app omitting ICM and FDE UIs                    | Required by the 4-persona UX specification (Enterprise-Support-AI-Agent-UX-by-persona.docx) and scenarios S-1 through S-8.                            |
| **D-4** | 2026-12-18 | Mandate a model-based brand-voice/tone evaluator (1–5 Likert + enterprise-polish rubric) as a pre-approval gate                                     | Manual tone review only; regex-only checks                | Author Round 1 feedback (OUT-006, REQ-016) to eliminate robotic filler and enforce business-impact acknowledgment.                                    |
| **D-5** | 2026-12-18 | Hide individual reviewer PII on /support/\* ('Reviewed by a Microsoft Support Specialist')                                                          | Displaying engineer first name (e.g., 'Reviewed by Dana') | Reconciles UX mockup with REQ-018 security/privacy guardrail prohibiting reviewer identity exposure.                                                  |
| **D-6** | 2026-12-18 | Use PostgreSQL + pgvector 0.8.7 for hybrid vector + BM25 storage alongside relational entities                                                      | Separate Qdrant/Weaviate cluster in v1                    | Minimizes operational complexity and enforces single-database transactional tenant isolation (DEC-007); can migrate to Qdrant later if scale demands. |

**16. Glossary**

| **Term**                     | **Meaning in this product**                                                                                                                                                         |
|------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **HITL**                     | Human-in-the-loop: mandatory review and approval by a Support Engineer before any AI-drafted reply is visible to the customer.                                                      |
| **Accuracy lock (95% lock)** | Global census threshold (\>=95% accuracy over \>=200 reviewed drafts) that must be met before any ticket type can graduate to autonomous send.                                      |
| **FDE**                      | Forward Deployed Engineer embedded with an enterprise account who manages tenant-private runbooks, tenant guardrails, and replay evaluations.                                       |
| **ICM**                      | Incident Management system/workflow used by Tier 2/3 Engineering ICM Owners to mitigate Sev-A, security, and multi-tenant outage events.                                            |
| **Blocked step**             | A step or command in an AI draft flagged by server-side faithfulness or brand/legal/tenant guardrails; rendered struck through in amber and prevents Approve & Send until resolved. |
| **Edit hotspot**             | A product area and draft section with elevated engineer edit rates surfaced in the FDE workspace to identify missing grounding documentation.                                       |
| **Replay evaluation**        | Batch execution of the agent pipeline against historical closed tickets (e.g., 200 tickets) to measure accuracy, groundedness, leaks, and Sev-A recall before raising autonomy.     |

**17. Change log**

| **Version** | **Date**   | **What changed**                                                                                                                                                                                   | **Why**                                                                         |
|-------------|------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| **1.0**     | 2026-12-18 | Initial Stage 1 intent.md (Round 1)                                                                                                                                                                | Established problem, guardrails, and initial 2-surface concept                  |
| **1.1**     | 2026-12-18 | Consolidated intent.md v1.1, CONSTRAINTS, 4-persona UX spec (S-1 to S-8), OpenTelemetry + Grafana 13.4.0 telemetry/dashboard spec, and verified Dec 2026 stack versions into the Praxis PRD format | Ready-to-build specification for Stage 2 architecture and Milestone M-0 kickoff |
