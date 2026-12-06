"""Argon2id passwords and opaque, revocable tokens. Never log credentials."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.services.db import Account, LoginSession, RateBucket, RefreshCredential

HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
KDF_LIMIT = BoundedSemaphore(2)
# A process-specific dummy hash makes absent-account attempts use the same Argon2 verification.
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: SecretStr = Field(min_length=12, max_length=256)

    @field_validator("username")
    @classmethod
    def canonical(cls, value: str) -> str:
        return value.lower()


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: SecretStr = Field(min_length=40, max_length=128)


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_at: datetime


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    role: str
    created_at: datetime


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def rate_limit(session: Session, identity: str, maximum: int) -> None:
    now = datetime.now(UTC)
    minute = int(now.timestamp()) // 60
    key = digest(f"{identity}:{minute}")
    statement = insert(RateBucket).values(key=key, count=1, expires_at=now + timedelta(minutes=2))
    count = session.scalar(
        statement.on_conflict_do_update(
            index_elements=[RateBucket.key], set_={"count": RateBucket.count + 1}
        ).returning(RateBucket.count)
    )
    # Persist rejected attempts too. Call only with a dedicated auth/limit transaction.
    session.commit()
    if count is None or count > maximum:
        raise EquityError("rate_limited", "Request limit reached; retry after one minute", 429)


def create_account(session: Session, credentials: Credentials, admin: bool = False) -> Account:
    with KDF_LIMIT:
        encoded = HASHER.hash(credentials.password.get_secret_value())
    account = Account(
        id=str(uuid4()),
        username=credentials.username,
        password_hash=encoded,
        role="admin" if admin else "user",
        disabled=False,
        created_at=datetime.now(UTC),
    )
    session.add(account)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise EquityError("account_unavailable", "Account cannot be created", 409) from exc
    return account


def issue(session: Session, account_id: str, settings: Settings) -> Tokens:
    now = datetime.now(UTC)
    access, refresh = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
    row = LoginSession(
        id=str(uuid4()),
        account_id=account_id,
        access_hash=digest(access),
        access_expires_at=now + timedelta(seconds=settings.access_token_seconds),
        expires_at=now + timedelta(seconds=settings.refresh_token_seconds),
    )
    session.add(row)
    session.flush()
    session.add(RefreshCredential(digest=digest(refresh), session_id=row.id))
    session.commit()
    return Tokens(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_seconds,
        refresh_expires_at=row.expires_at,
    )


def login(session: Session, credentials: Credentials, settings: Settings) -> Tokens:
    account = session.scalar(select(Account).where(Account.username == credentials.username))
    valid: bool
    try:
        with KDF_LIMIT:
            valid = HASHER.verify(
                account.password_hash if account else DUMMY_HASH,
                credentials.password.get_secret_value(),
            )
    except (VerificationError, InvalidHashError):
        valid = False
    if not valid or account is None or account.disabled:
        raise EquityError("unauthorized", "Invalid account credentials", 401)
    return issue(session, account.id, settings)


def authenticate(session: Session, supplied: str) -> tuple[Account, LoginSession]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{64}", supplied):
        raise EquityError("unauthorized", "Valid access token required", 401)
    now = datetime.now(UTC)
    row = session.scalar(
        select(LoginSession).where(
            LoginSession.access_hash == digest(supplied),
            LoginSession.revoked_at.is_(None),
            LoginSession.access_expires_at > now,
            LoginSession.expires_at > now,
        )
    )
    account = session.get(Account, row.account_id) if row else None
    if row is None or account is None or account.disabled:
        raise EquityError("unauthorized", "Valid access token required", 401)
    return account, row


def refresh(session: Session, token: str, settings: Settings) -> Tokens:
    # Lock session first so two refresh tokens from one family serialize in a consistent order.
    session_id = session.scalar(
        select(RefreshCredential.session_id).where(RefreshCredential.digest == digest(token))
    )
    row = (
        session.scalar(select(LoginSession).where(LoginSession.id == session_id).with_for_update())
        if session_id
        else None
    )
    credential = session.get(RefreshCredential, digest(token)) if row else None
    now = datetime.now(UTC)
    if row is None or credential is None:
        raise EquityError("unauthorized", "Valid refresh token required", 401)
    account = session.get(Account, row.account_id)
    if credential.consumed_at is not None:
        row.revoked_at = now
        session.commit()  # Replay revocation survives the error response.
        raise EquityError("unauthorized", "Refresh credential reused; session revoked", 401)
    if row.revoked_at or row.expires_at <= now or account is None or account.disabled:
        raise EquityError("unauthorized", "Valid refresh token required", 401)
    credential.consumed_at = now
    access, replacement = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
    row.access_hash = digest(access)
    row.access_expires_at = min(
        row.expires_at, now + timedelta(seconds=settings.access_token_seconds)
    )
    session.add(RefreshCredential(digest=digest(replacement), session_id=row.id))
    session.commit()
    return Tokens(
        access_token=access,
        refresh_token=replacement,
        expires_in=int((row.access_expires_at - now).total_seconds()),
        refresh_expires_at=row.expires_at,
    )


def revoke_all(session: Session, account_id: str) -> None:
    session.execute(
        update(LoginSession)
        .where(LoginSession.account_id == account_id, LoginSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    session.commit()
