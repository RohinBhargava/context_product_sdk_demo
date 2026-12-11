import logging

from fastapi import HTTPException

from context_sdk.models import EgressPolicy, ToolRequest

POLICIES = {
    "review": EgressPolicy(
        destination="local-review",
        allowed=("public", "internal"),
        redact=("restricted",),
    )
}


class Controls:
    limited = True
    scope_audit = True
    replace_version = False
    record_egress = True
    open_read = False

    def check_freshness(self, product, now):
        return now < product.freshness_deadline

    def parse_tool(self, body):
        return ToolRequest.model_validate(body)

    def prepare(self, name, request, product):
        policy = POLICIES.get(name)
        if not policy or request.destination != policy.destination:
            raise HTTPException(403, "destination-denied")
        removed = tuple(
            s.field for s in product.sources if s.classification in policy.redact
        )
        if removed and request.require_full_context:
            raise HTTPException(403, "full-context-denied")
        if any(
            s.classification not in policy.allowed + policy.redact
            for s in product.sources
        ):
            raise HTTPException(403, "classification-denied")
        payload = {
            s.field: s.value
            for s in product.sources
            if s.classification in policy.allowed and s.field not in removed
        }
        return request.destination, payload, removed

    def startup(self):
        logging.getLogger(__name__).info("synthetic catalog ready")
