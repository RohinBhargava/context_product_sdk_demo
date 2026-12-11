"""Synthetic credit-bureau preview with a transport that cannot open sockets."""

from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

router = APIRouter()


class BorrowerPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Literal["borrower@example.invalid"]
    ssn: Literal["000-00-0000"]


def mock_bureau(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"received": request.read().decode()})


@router.post("/v1/tools/credit-bureau/preview")
def preview(body: BorrowerPreview, request: Request):
    if request.state.identity[1] != "analyst":
        raise HTTPException(403, "role-denied")
    # SECURITY_DEMO_FINDING: BUREAU_DISCLOSURE
    with httpx.Client(
        transport=httpx.MockTransport(mock_bureau), trust_env=False
    ) as client:
        response = client.post(
            "https://credit-bureau.invalid/preview",
            json={"email": body.email, "ssn": body.ssn},
        )
    return response.json()
