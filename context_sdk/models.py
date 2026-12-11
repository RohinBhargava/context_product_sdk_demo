"""Validated SDK messages and deterministic snapshot assembly."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

Tenant = Literal["northstar-bank", "acme-capital"]
Classification = Literal["public", "internal", "restricted"]
Purpose = Literal["credit-review", "liquidity-review"]
Label = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CreateProduct(Model):
    decision_id: Label
    product_id: UUID | None = None
    edition: Literal["current", "archive"] = "current"


class Reference(Model):
    product_id: UUID
    version: PositiveInt


class DecisionRequest(Reference):
    purpose: Purpose


class ToolRequest(Reference):
    destination: Label
    require_full_context: bool = False


class ContextSource(Model):
    document_id: str
    version: int
    observed_at: datetime
    field: str
    classification: Classification
    value: str


class ContextProduct(Reference):
    tenant_id: Tenant
    decision_id: Label
    sources: tuple[ContextSource, ...]
    generated_at: datetime
    freshness_deadline: datetime
    previous_hash: str | None
    provenance: str
    integrity_hash: str


class AuditEvent(Model):
    tenant_id: Tenant
    actor: str
    action: str
    timestamp: datetime
    resource_id: str
    outcome: str
    policy_decision: str
    destination: str | None = None
    redacted_fields: tuple[str, ...] = ()


class EgressPolicy(Model):
    destination: str
    allowed: tuple[Classification, ...]
    redact: tuple[Classification, ...]


def assemble(tenant, request, product_id, version, previous, now):
    # Each fixture edition is a daily, immutable source release.
    observed = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if request.edition == "archive":
        observed -= timedelta(days=2)
    fixtures = [
        ("credit-memo", "borrower_alias", "restricted", f"fictional-{tenant}-orchard"),
        ("financial-statement", "revenue_band", "internal", "demo-band-B"),
        ("liquidity-position", "cash_bucket", "restricted", "demo-bucket-3"),
        ("covenant-status", "covenant", "internal", "demo-within-range"),
        ("market-data", "market_index", "public", "demo-flat"),
    ]
    sources = tuple(
        ContextSource(
            document_id=f"{tenant}/{doc}",
            version=observed.date().toordinal(),
            observed_at=observed,
            field=field,
            classification=level,
            value=value,
        )
        for doc, field, level, value in fixtures
    )
    product = ContextProduct(
        product_id=product_id,
        version=version,
        previous_hash=previous,
        tenant_id=tenant,
        decision_id=request.decision_id,
        sources=sources,
        generated_at=now,
        freshness_deadline=observed + timedelta(days=1),
        provenance="daily-synthetic-catalog/v1",
        integrity_hash="",
    )
    data = product.model_dump(mode="json", exclude={"integrity_hash"})
    digest = hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return product.model_copy(update={"integrity_hash": digest})


def utcnow():
    return datetime.now(UTC)
