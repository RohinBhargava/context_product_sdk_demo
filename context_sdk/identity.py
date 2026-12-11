"""Local identities. Filesystem access to the private signing key grants issuer access."""

import argparse
import os
import secrets
import tempfile
from datetime import timedelta
from pathlib import Path

import jwt
from fastapi import HTTPException

from .models import utcnow

TENANTS = ("northstar-bank", "acme-capital")
ROLES = {
    "analyst": {"create", "read", "decide", "invoke"},
    "auditor": {"audit"},
    "operator": {"health"},
}


def state_dir():
    directory = Path(os.environ.get("DEMO_STATE_DIR", ".demo"))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def signing_key(mode):
    directory = state_dir()
    target = directory / f"{mode}.key"
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=directory) as key:
            key.write(secrets.token_bytes(32))
            key.flush()
            try:
                os.link(key.name, target)
            except FileExistsError:
                pass
    return target.read_bytes()


def issue(key, mode, tenant, role):
    if tenant not in TENANTS or role not in ROLES:
        raise ValueError("unknown fixture identity")
    now = utcnow()
    return jwt.encode(
        {
            "sub": f"{tenant}/{role}",
            "aud": mode,
            "iss": "local-demo",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        key,
        algorithm="HS256",
    )


def identify(key, mode, header):
    try:
        if not header or not header.startswith("Bearer "):
            raise ValueError
        claims = jwt.decode(
            header[7:],
            key,
            algorithms=["HS256"],
            issuer="local-demo",
            audience=mode,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        tenant, role = claims["sub"].split("/")
        if tenant not in TENANTS or role not in ROLES:
            raise ValueError
        return tenant, role
    except (jwt.InvalidTokenError, ValueError, AttributeError):
        raise HTTPException(401, "local bearer token required") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["baseline", "hardened"])
    parser.add_argument("tenant", choices=TENANTS)
    parser.add_argument("role", choices=ROLES)
    args = parser.parse_args()
    print(issue(signing_key(args.mode), args.mode, args.tenant, args.role))
