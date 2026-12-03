"""API-key auth, one or more keys per organization. Browser sign-in (magic link, app/api/auth.py)
issues the same kind of key, tied to a user and with an expiry: one auth path for everything.

Key format: `t2b_<prefix>_<secret>`. Only the sha256 of the whole key is stored; the prefix
is a public lookup handle so verification is one indexed row plus a constant-time compare.
Send it as `Authorization: Bearer <key>` or `X-API-Key: <key>`. Browsers hold their session key in
an HttpOnly cookie instead (`t2b_session`), so page scripts can never read it; cookie-authenticated
writes must come from this site (checked with Sec-Fetch-Site / Origin, on top of SameSite=Lax).
"""

import hashlib
import hmac
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import SessionLocal
from app.db.models import ApiKey, Membership, Organization
from app.db.tenancy import bind, system_session


@dataclass(frozen=True)
class Principal:
    org_id: str
    api_key_id: str
    user_id: str | None = None  # set for a signed-in person's browser session


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_org(db: Session, name: str) -> Organization:
    org = Organization(name=name)
    db.add(org)
    db.flush()
    return org


def create_key(
    db: Session, org_id: str, name: str = "default", user_id: str | None = None, expires_at: datetime | None = None
) -> str:
    """Returns the full key. It's shown once and can't be recovered later."""
    prefix = secrets.token_hex(4)
    key = f"t2b_{prefix}_{secrets.token_urlsafe(32)}"
    db.add(
        ApiKey(
            organization_id=org_id, name=name, prefix=prefix, key_hash=_hash(key), user_id=user_id,
            expires_at=expires_at,
        )
    )  # fmt: skip
    db.flush()
    return key


def create_session(db: Session, org_id: str, user_id: str, email: str) -> str:
    """A browser session for a signed-in person: a key that lapses after SESSION_DAYS."""
    expires = datetime.now(UTC) + timedelta(days=get_settings().session_days)
    return create_key(db, org_id, f"Browser session · {email}", user_id=user_id, expires_at=expires)


def verify(key: str) -> Principal | None:
    parts = key.split("_")
    if len(parts) < 3 or parts[0] != "t2b":
        return None
    with system_session() as db:
        row = db.scalars(
            select(ApiKey).where(
                ApiKey.prefix == parts[1],
                ApiKey.revoked_at.is_(None),
                or_(ApiKey.expires_at.is_(None), ApiKey.expires_at > datetime.now(UTC)),
            )
        ).first()
    if row is None or not hmac.compare_digest(row.key_hash, _hash(key)):
        return None
    return Principal(org_id=row.organization_id, api_key_id=row.id, user_id=row.user_id)


COOKIE = "t2b_session"
_SAFE = {"GET", "HEAD", "OPTIONS"}


def set_session_cookie(response: Response, request: Request, key: str, max_age: int) -> None:
    response.set_cookie(
        COOKIE, key, max_age=max_age, httponly=True, samesite="lax", path="/",
        secure=request.url.scheme == "https",
    )  # fmt: skip


def clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=request.url.scheme == "https")


def _same_site(request: Request) -> bool:
    """A cookie-authenticated write must come from this site's own pages."""
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site is not None:
        return fetch_site in ("same-origin", "none")
    origin = request.headers.get("origin")  # older browsers: fall back to Origin vs Host
    return origin is None or origin.split("://", 1)[-1] == request.headers.get("host")


def principal(request: Request) -> Principal:
    auth = request.headers.get("authorization", "")
    key = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else request.headers.get("x-api-key", "")
    if not key and (key := request.cookies.get(COOKIE, "")) and request.method not in _SAFE and not _same_site(request):
        raise HTTPException(403, "Cross-site request refused")
    found = verify(key) if key else None
    if found is None:
        raise HTTPException(401, "Missing or invalid API key", headers={"WWW-Authenticate": "Bearer"})
    return found


def role_of(who: Principal) -> str:
    """An integration API key acts for the whole workspace; a person has their membership's role."""
    if who.user_id is None:
        return "owner"
    with system_session() as db:
        m = db.scalars(
            select(Membership).where(Membership.organization_id == who.org_id, Membership.user_id == who.user_id)
        ).first()
    return m.role if m else "member"


def owner_only(request: Request) -> None:
    """Dependency for workspace-admin actions: API keys, invitations, sharing, deleting a process."""
    if role_of(principal(request)) != "owner":
        raise HTTPException(403, "Only a workspace owner can do this")


CurrentPrincipal = Annotated[Principal, Depends(principal)]


def get_db(who: CurrentPrincipal) -> Iterator[Session]:
    """Request DB session, scoped to the caller's organization (see app/db/tenancy.py)."""
    with SessionLocal() as db:
        db.info["api_key_id"] = who.api_key_id
        yield bind(db, who.org_id)


DB = Annotated[Session, Depends(get_db)]
