"""Collect synthetic evidence by calling the actual local API in a temporary database."""

import argparse
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from context_sdk.api import make_app
from context_sdk.identity import issue
from hardened.controls import POLICIES, Controls

ROOT = Path(__file__).resolve().parents[1]
FLOW = """flowchart LR
  preview[Baseline borrower preview] -->|Synthetic email and SSN| bureau[In-process credit bureau mock]
  catalog[Synthetic tenant catalog] --> snapshot[Versioned SQLite snapshot]
  snapshot --> decision[Decision and freshness check]
  snapshot --> policy[Destination and classification policy]
  policy --> workflow[Workflow step] --> agent[Agent tool] --> mcp[Local MCP client] --> receipt[In-memory receipt]
  policy --> audit[Tenant audit log]
  decision --> audit
"""


def collect():
    with TemporaryDirectory() as tmp:
        key = secrets.token_bytes(32)
        with TestClient(
            make_app("hardened", Controls(), Path(tmp) / "db", key)
        ) as client:

            def call(method, path, status, body=None, role="analyst"):
                token = issue(key, "hardened", "northstar-bank", role)
                result = client.request(
                    method,
                    path,
                    json=body,
                    headers={"Authorization": f"Bearer {token}"},
                )
                result.raise_for_status() if status < 400 else None
                if result.status_code != status:
                    raise RuntimeError(
                        f"{path} returned {result.status_code}, expected {status}"
                    )
                return result.json()

            for edition in ("current", "archive"):
                product = call(
                    "POST",
                    "/v1/context-products",
                    201,
                    {"edition": edition, "decision_id": f"review-{edition}"},
                )
                ref = {name: product[name] for name in ("product_id", "version")}
                call(
                    "POST",
                    "/v1/decisions",
                    201 if edition == "current" else 409,
                    ref | {"purpose": "credit-review"},
                )
                if edition == "current":
                    for dest, status in [("local-review", 200), ("unapproved", 403)]:
                        call(
                            "POST",
                            "/v1/tools/review/invoke",
                            status,
                            ref | {"destination": dest},
                        )
            return call("GET", "/v1/audit-events", 200, role="auditor")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("evidence"))
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    (out / "flow.mmd").write_text(FLOW)
    (out / "paths.txt").write_text(
        "Catalog -> SQLite snapshot -> decision record\n"
        "Snapshot -> policy -> workflow -> agent -> MCP stub -> local receipt\n"
        "Creation/read/decision/policy/egress -> SQLite tenant audit log\n"
        "Baseline fixture environment -> local application log\n"
        "Baseline borrower preview -> synthetic email and SSN -> in-process credit bureau mock\n"
    )
    (out / "policies.json").write_text(
        json.dumps({k: v.model_dump() for k, v in POLICIES.items()}, indent=2) + "\n"
    )
    (out / "audit.json").write_text(json.dumps(collect(), indent=2) + "\n")
    (out / "controls.md").write_text((ROOT / "baseline/SECURITY_DEMO.md").read_text())


if __name__ == "__main__":
    main()
