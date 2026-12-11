# Baseline finding register

Marked sites are in `baseline/controls.py` and `baseline/bureau.py`. The shared API executes these choices. The local receipt shows exactly what the mock destination receives.

| Identifier | Affected flow and consequence | Hardened counterpart |
|---|---|---|
| TENANT | Auditor → event list includes another tenant's activity. | Filter on the verified identity's tenant. |
| AUTHZ | Authenticated operator → sensitive tenant snapshot bypasses the reader role. | Require the read capability. |
| MUTABLE | Catalog refresh → existing version changes, invalidating a prior decision reference. | Insert a new revision under a serialized transaction and chain its hash. SQLite triggers reject updates and deletes. |
| STALE | Expired edition → decision record can use outdated inputs. | Compare UTC decision time with the source-derived deadline. |
| DESTINATION | Tool argument → arbitrary receipt label lets callers choose the sink. | Match both tool and destination against the policy inventory. |
| REDACTION | Snapshot → receipt includes restricted borrower and liquidity fields. | Remove restricted fields before constructing the first adapter payload. Deny full-context requests when removal is required. |
| AUDIT | Tool → receipt leaves no evidence of policy or egress. | Record attempt, policy decision and final outcome in the same transaction. |
| VALIDATION | Loose tool body → missing fields acquire implicit defaults and extra keys pass. | Require the typed reference and destination and forbid extra fields. |
| UNBOUNDED | Incoming tool requests → parser and worker have no application budget. | Bound actual body bytes to 16 KiB and tool requests to 20 per identity per minute per worker. |
| LOGGING | Mock environment → local log contains the synthetic DEMO_API_KEY value. | Log only a fixed readiness message. |
| BUREAU_DISCLOSURE | Authenticated baseline preview → mock bureau receives the synthetic borrower email and SSN without redaction. | Hardened mode does not register this preview. Its review adapter projects allowed fields before invocation. |
