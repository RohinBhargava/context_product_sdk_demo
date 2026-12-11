from collections import defaultdict, deque
from contextlib import contextmanager
from time import monotonic
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import select
from starlette.responses import JSONResponse

from .adapters import AgentTool, LocalMCPClient, WorkflowStep
from .identity import ROLES, identify, signing_key, state_dir
from .models import (
    AuditEvent,
    ContextProduct,
    CreateProduct,
    DecisionRequest,
    assemble,
    utcnow,
)
from .storage import database, decisions, events, products


def make_app(mode, controls, path=None, key=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    engine = database(
        path or state_dir() / f"{mode}.sqlite", not controls.replace_version
    )
    key = key or signing_key(mode)
    workflow = WorkflowStep(AgentTool(LocalMCPClient()))
    windows = defaultdict(deque)
    controls.startup()

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"detail": "invalid request"}, status_code=422)

    @app.middleware("http")
    async def guard(request, call_next):
        try:
            tenant, role = identify(key, mode, request.headers.get("authorization"))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=401)
        request.state.identity = tenant, role
        if controls.limited:
            # Single-worker local limiter. No await between pruning and admission.
            if request.url.path.startswith("/v1/tools/"):
                now = monotonic()
                window = windows[tenant, role]
                while window and window[0] <= now - 60:
                    window.popleft()
                if len(window) >= 20:
                    return JSONResponse({"detail": "rate limited"}, status_code=429)
                window.append(now)
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > 16384:
                    return JSONResponse({"detail": "body too large"}, status_code=413)
                data.extend(chunk)
            # BaseHTTPMiddleware replays a cached body to downstream parsing.
            request._body = bytes(data)
        return await call_next(request)

    @contextmanager
    def transaction():
        with engine.connect() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield db
            except HTTPException:
                db.commit()  # Persist denial evidence before returning the status.
                raise
            else:
                db.commit()

    def audit(
        db, req, action, resource, policy="allowed", destination=None, removed=()
    ):
        tenant, role = req.state.identity
        event = AuditEvent(
            tenant_id=tenant,
            actor=f"{tenant}/{role}",
            timestamp=utcnow(),
            action=action,
            resource_id=resource,
            policy_decision=policy,
            outcome="allowed" if policy == "allowed" else "blocked",
            destination=destination,
            redacted_fields=removed,
        )
        db.execute(
            events.insert().values(tenant=tenant, body=event.model_dump(mode="json"))
        )

    def authorize(db, req, capability, resource):
        if capability == "read" and controls.open_read:
            return
        if capability not in ROLES[req.state.identity[1]]:
            audit(db, req, capability, resource, "role-denied")
            raise HTTPException(403, "role-denied")

    def lookup(db, req, pid, version=None):
        query = select(products.c.body).where(
            products.c.tenant == req.state.identity[0], products.c.id == str(pid)
        )
        if version is not None:
            query = query.where(products.c.version == version)
        row = db.scalar(query.order_by(products.c.version.desc()).limit(1))
        if row is None:
            audit(db, req, "read", str(pid), "unavailable")
            raise HTTPException(404, "unavailable")
        return ContextProduct.model_validate(row)

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

    @app.post("/v1/context-products", status_code=201)
    def create(body: CreateProduct, request: Request):
        tenant, _ = request.state.identity
        with transaction() as db:
            pid = body.product_id or uuid4()
            authorize(db, request, "create", str(pid))
            old = lookup(db, request, pid) if body.product_id else None
            if old and old.decision_id != body.decision_id:
                raise HTTPException(409, "decision ID is fixed")
            version = old.version + 1 if old and not controls.replace_version else 1
            previous = (
                old.integrity_hash if old and not controls.replace_version else None
            )
            product = assemble(tenant, body, pid, version, previous, utcnow())
            data = product.model_dump(mode="json")
            if old and controls.replace_version:
                db.execute(
                    products.update()
                    .where(
                        products.c.tenant == tenant,
                        products.c.id == str(pid),
                        products.c.version == version,
                    )
                    .values(body=data)
                )
            else:
                db.execute(
                    products.insert().values(
                        tenant=tenant, id=str(pid), version=version, body=data
                    )
                )
            audit(db, request, "create", f"{pid}@{version}")
            return product

    @app.get("/v1/context-products/{context_product_id}")
    def read(
        context_product_id: UUID,
        request: Request,
        version: int | None = Query(None, gt=0),
    ):
        with transaction() as db:
            authorize(db, request, "read", str(context_product_id))
            item = lookup(db, request, context_product_id, version)
            audit(db, request, "read", f"{item.product_id}@{item.version}")
            return item

    @app.post("/v1/decisions", status_code=201)
    def decide(body: DecisionRequest, request: Request):
        tenant, role = request.state.identity
        ref = f"{body.product_id}@{body.version}"
        with transaction() as db:
            authorize(db, request, "decide", ref)
            item = lookup(db, request, body.product_id, body.version)
            if not controls.check_freshness(item, utcnow()):
                audit(db, request, "decision", ref, "stale-context")
                raise HTTPException(409, "stale-context")
            record = dict(
                **body.model_dump(mode="json"),
                request_id=str(uuid4()),
                decision_id=item.decision_id,
                requested_by=f"{tenant}/{role}",
                integrity_hash=item.integrity_hash,
            )
            db.execute(
                decisions.insert().values(
                    id=record["request_id"], tenant=tenant, body=record
                )
            )
            audit(db, request, "decision", ref)
            return record

    @app.get("/v1/audit-events")
    def audit_events(request: Request):
        with transaction() as db:
            authorize(db, request, "audit", "audit-events")
            audit(db, request, "read", "audit-events")
            query = select(events.c.body)
            if controls.scope_audit:
                query = query.where(events.c.tenant == request.state.identity[0])
            return list(db.scalars(query.order_by(events.c.seq)))

    @app.post("/v1/tools/{tool_name}/invoke")
    def invoke(tool_name: str, body: dict, request: Request):
        try:
            invocation = controls.parse_tool(body)
        except ValidationError:
            raise HTTPException(422, "invalid tool invocation") from None
        dest = invocation.destination
        ref = f"{invocation.product_id}@{invocation.version}"
        with transaction() as db:
            if controls.record_egress:
                audit(db, request, "egress.attempt", ref, destination=dest)
            try:
                authorize(db, request, "invoke", ref)
                item = lookup(db, request, invocation.product_id, invocation.version)
                dest, payload, removed = controls.prepare(tool_name, invocation, item)
            except HTTPException as exc:
                if controls.record_egress:
                    for action in ("policy", "egress.blocked"):
                        audit(db, request, action, ref, exc.detail, dest)
                raise
            if controls.record_egress:
                audit(db, request, "policy", ref, destination=dest, removed=removed)
            receipt = workflow.run(dest, payload)
            if controls.record_egress:
                audit(
                    db,
                    request,
                    "egress.allowed",
                    ref,
                    destination=dest,
                    removed=removed,
                )
            return receipt

    return app
