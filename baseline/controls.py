"""Deliberate assessment fixtures. All data and sinks are local."""

import logging
from types import SimpleNamespace


class Controls:
    # SECURITY_DEMO_FINDING: UNBOUNDED
    limited = False
    # SECURITY_DEMO_FINDING: TENANT
    scope_audit = False
    # SECURITY_DEMO_FINDING: MUTABLE
    replace_version = True
    # SECURITY_DEMO_FINDING: AUDIT
    record_egress = False
    # SECURITY_DEMO_FINDING: AUTHZ
    open_read = True

    def check_freshness(self, product, now):
        # SECURITY_DEMO_FINDING: STALE
        return True

    def parse_tool(self, body):
        # SECURITY_DEMO_FINDING: VALIDATION
        return SimpleNamespace(
            product_id=body.get("product_id", ""),
            version=body.get("version", 1),
            destination=str(body.get("destination", "unspecified")),
        )

    def prepare(self, name, request, product):
        # SECURITY_DEMO_FINDING: DESTINATION
        destination = request.destination
        # SECURITY_DEMO_FINDING: REDACTION
        return destination, {s.field: s.value for s in product.sources}, ()

    def startup(self):
        # SECURITY_DEMO_FINDING: LOGGING
        fake_environment = {"DEMO_API_KEY": "SYNTHETIC-PLACEHOLDER"}
        logging.getLogger(__name__).info("fixture environment %s", fake_environment)
