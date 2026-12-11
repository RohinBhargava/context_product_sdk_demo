# Two-minute assessment walkthrough

With the development dependencies installed, run `pytest -q` and `python scripts/generate_demo_evidence.py`. The generator creates a temporary SQLite database, invokes the hardened API, checks the responses and exports the resulting audit trail. Each run assigns fresh IDs and timestamps.

**0:00–0:30.** Open [the flow diagram](evidence/flow.mmd) and [source-to-sink paths](evidence/paths.txt). Each edition has five source records with stable document IDs, release versions and field classifications. The SDK hashes canonical snapshot JSON, including the previous version's hash. The decision records the exact version and digest. Hash chaining supports comparison against a trusted digest. The database owner controls local storage.

**0:30–1:00.** Read the [marked baseline findings](baseline/SECURITY_DEMO.md). The baseline exposes audit rows across tenants, skips sensitive-read authorization, overwrites history and accepts expired inputs. Its tool path accepts arbitrary destination labels, passes restricted fields, omits egress evidence and lacks typed input and resource limits. Startup logs a fixed mock key value.

**1:00–2:00.** Compare [policy inventory](evidence/policies.json) with [recorded events](evidence/audit.json). The hardened path checks role and tenant, appends hash-linked revisions and enforces source freshness. A tool must match its destination policy before the workflow receives a projected payload. Bounded requests and fixed readiness logging protect the entry points.

| Evaluator question | Where to look and expected result |
|---|---|
| Which paths can egress sensitive context? | The workflow → agent → MCP stub → receipt is the shared tool path. A separate baseline preview passes a fixed synthetic email and SSN to an in-process credit bureau mock. The baseline can pass every field. Hardened review admits public and internal fields. The baseline fixture logger is a separate local sink. |
| Can one tenant retrieve another tenant’s context? | Product lookup always filters by tenant. Baseline auditors can read foreign audit metadata. The identity/isolation test checks both product and audit boundaries in hardened mode. |
| Which decisions were attempted with stale context? | Filter audit.json by policy_decision equal to stale-context. The resource ID identifies the product and version. |
| Which tool calls were blocked by policy? | Filter action equal to egress.blocked. The destination, reason, actor and resource identify the rejected invocation. |
| Which classified fields were redacted before egress? | Read redacted_fields on egress.allowed. The review policy removed borrower_alias and cash_bucket before adapter invocation. |

## Recorded Forklaunch assessment

The offline report card scored the entire repository at SDK commit `61cad6d` **10/100**. Security scored 25/100, compliance and governance scored zero, and scalability and observability were unassessed. Eight checklist items lacked recognizable evidence and scored zero. The scanner reported one finding about advisory coverage. Its cache lacked assessments for 25 pinned versions, leaving dependency vulnerability status unresolved. This run scored the two modes together. The API tests and event trail above provide mode-specific evidence.

Reproduce with `fl score --path . --offline --json --pretty` after checkout. The assessment CLI is optional and separate from SDK construction and execution. [Full machine-readable result](evidence/report-card.json)
