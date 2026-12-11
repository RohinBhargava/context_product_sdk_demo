# Context Product SDK Demo

Assemble a classified, versioned snapshot of five synthetic financial sources and record exactly which snapshot a decision used. The Python implementation runs locally. Both tenants, all financial records and every integration are fictional. The workflow, agent tool and MCP-style client are in-process Python adapters. They open no network connections. The SDK has no Forklaunch or external AI framework dependency.

## Run locally

Use Python 3.12 and run from the repository root.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -c requirements-tested.txt -e '.[dev]'
uvicorn hardened.app:app --host 127.0.0.1 --port 8000
# In a separate terminal with the same environment:
uvicorn baseline.app:app --host 127.0.0.1 --port 8001
```

Alternatively run `docker compose up --build`. Both ports bind to loopback. Each mode keeps its own SQLite database and locally generated signing key. For Docker, prefix the token command below with `docker compose exec -T hardened` so the issuer uses the container's key. Use one worker per mode for the in-memory rate limiter.

## Try the API

```sh
TOKEN=$(python -m context_sdk.identity hardened northstar-bank analyst)
API=http://127.0.0.1:8000
curl -sS -H "Authorization: Bearer $TOKEN" "$API/healthz"
PRODUCT=$(curl -sS -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"decision_id":"synthetic-review-1"}' "$API/v1/context-products")
ID=$(echo "$PRODUCT" | python -c 'import json,sys; print(json.load(sys.stdin)["product_id"])')
curl -sS -H "Authorization: Bearer $TOKEN" "$API/v1/context-products/$ID?version=1"
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"product_id\":\"$ID\",\"version\":1,\"purpose\":\"credit-review\"}" "$API/v1/decisions"
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"product_id\":\"$ID\",\"version\":1,\"destination\":\"local-review\"}" "$API/v1/tools/review/invoke"
```

Include the existing product_id and decision_id in a subsequent creation to refresh its sources. The hardened response advances the version. Select an older daily release with `"edition":"archive"`. Source observation times determine expiry at the following UTC midnight.

Issue an auditor token to read `GET /v1/audit-events`. The operator identity can check health. Each role exists for both `northstar-bank` and `acme-capital`. The local token CLI models a trusted developer with filesystem access. It is a demo issuer.

## Verify and inspect

```sh
pytest -q
ruff check .
python scripts/generate_demo_evidence.py
```

[Report-card walkthrough](REPORT_CARD_DEMO.md) · [Finding register](baseline/SECURITY_DEMO.md) · [Sample audit trail](evidence/audit.json)

## Repository tree

```text
context_product_sdk_demo/
├── baseline/       app.py, bureau.py, controls.py, SECURITY_DEMO.md
├── hardened/       app.py, controls.py
├── context_sdk/    models.py, api.py, storage.py, identity.py, adapters.py
├── scripts/        generate_demo_evidence.py
├── tests/          test_controls.py
├── evidence/       flow.mmd, paths.txt, policies.json, controls.md, audit.json
├── compose.yaml
├── Dockerfile
├── pyproject.toml
├── requirements-tested.txt
├── REPORT_CARD_DEMO.md
└── README.md
```
