"""Teacher invitations: mint, hash, verify, consume. Step 1 and 2 of the P1 workflow.

Design rules, each of which exists because of a specific way invitations go wrong:

* **The raw token never reaches the database.** Only a SHA-256 hash is stored, so a leaked
  ``edu_invite`` row cannot be replayed as a working link. The raw token exists once, in the link
  handed to the invitee.
* **The email never reaches the database either**, only a hash of its normalized form. A teacher can
  still be told "this address already has an open invitation" without the table becoming an address
  book.
* **Single use, and time limited.** Consuming an invite is a conditional update that must match an
  unconsumed, unexpired row; a replay matches nothing rather than creating a second enrollment.
* **Accepting is not consenting.** Consuming the token creates the member and an ``invited``
  enrollment. Only a recorded consent moves it to ``active`` — enforced by a CHECK constraint in the
  schema, not by this module.
* **Consumption is the one operation that needs the service key**, because matching a token hash
  means reading a row the invitee cannot yet see. It is therefore the only thing here that a server
  module performs, and it is audited.

No Supabase client, no Streamlit, no I/O: all of this is testable without a database.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

#: Raw token length in bytes before encoding. 32 bytes is 256 bits.
TOKEN_BYTES = 32

#: How long an invitation stays usable.
DEFAULT_TTL_HOURS = 168  # seven days

#: Bounds, so a caller cannot mint something immortal or already dead.
MIN_TTL_HOURS, MAX_TTL_HOURS = 1, 720

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+\.[^@\s]+$")


class InviteError(ValueError):
    """Raised when an invitation cannot be minted or consumed, with a reason fit to show a person."""


@dataclass(frozen=True)
class MintedInvite:
    """What minting produces: a raw token for the link, and only hashes for the database."""

    raw_token: str
    token_hash: str
    email_hash: str
    expires_at: datetime

    def as_row(self, *, teacher_member_id: str, org_id: str | None = None) -> dict:
        """The database row. Deliberately contains no raw token and no address."""
        return {
            "teacher_member_id": teacher_member_id,
            "org_id": org_id,
            "token_hash": self.token_hash,
            "email_hash": self.email_hash,
            "expires_at": self.expires_at.isoformat(),
        }


def normalize_email(raw: str) -> str:
    """Lowercase and trim. Nothing cleverer: dots and plus-addressing are meaningful at some hosts."""
    return str(raw or "").strip().lower()


def is_plausible_email(raw: str) -> bool:
    return bool(_EMAIL_RE.match(normalize_email(raw)))


def hash_token(raw_token: str) -> str:
    """SHA-256 of the raw token. No salt: the token is already 256 bits of entropy, and the hash
    must be reproducible from the token alone to be looked up."""
    return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()


def hash_email(raw_email: str, *, pepper: str = "") -> str:
    """Hash of the normalized address.

    An address has far too little entropy to resist a dictionary attack on its own, so a deployment
    should set a server-side pepper. Without one this is a convenience key, not a protection, and
    callers are told so rather than being allowed to assume otherwise.
    """
    normalized = normalize_email(raw_email)
    if not normalized:
        return ""
    if pepper:
        return hmac.new(pepper.encode("utf-8"), normalized.encode("utf-8"), hashlib.sha256).hexdigest()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def mint_invite(
    *,
    email: str,
    ttl_hours: int = DEFAULT_TTL_HOURS,
    pepper: str = "",
    now: datetime | None = None,
) -> MintedInvite:
    """Create a single-use invitation. Raises :class:`InviteError` on anything malformed."""
    if not is_plausible_email(email):
        raise InviteError("That does not look like an email address.")
    hours = int(ttl_hours or 0)
    if not (MIN_TTL_HOURS <= hours <= MAX_TTL_HOURS):
        raise InviteError(
            f"An invitation must last between {MIN_TTL_HOURS} and {MAX_TTL_HOURS} hours."
        )
    moment = now or datetime.now(timezone.utc)
    raw = secrets.token_urlsafe(TOKEN_BYTES)
    return MintedInvite(
        raw_token=raw,
        token_hash=hash_token(raw),
        email_hash=hash_email(email, pepper=pepper),
        expires_at=moment + timedelta(hours=hours),
    )


def invite_link(base_url: str, raw_token: str) -> str:
    """The link the invitee receives. The token travels here and nowhere else."""
    base = str(base_url or "").strip().rstrip("/")
    token = str(raw_token or "").strip()
    if not base or not token:
        return ""
    return f"{base}/?edu_invite={token}"


def token_from_link_params(params: dict) -> str:
    """Pull the raw token out of query parameters, accepting Streamlit's list-valued form."""
    raw = (params or {}).get("edu_invite")
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    return str(raw or "").strip()


@dataclass(frozen=True)
class InviteRow:
    """The stored invitation, as read back by the server module that consumes it."""

    id: str
    teacher_member_id: str
    token_hash: str
    expires_at: datetime
    consumed_at: datetime | None = None
    org_id: str | None = None
    #: Set when the teacher cancels the invitation. Distinct from consumed_at on purpose: a
    #: cancelled link was never redeemed, and recording it as consumed would make the audit lie.
    revoked_at: datetime | None = None


def consumption_refusal(
    row: InviteRow | None,
    raw_token: str,
    *,
    accepting_auth_user_id: str = "",
    now: datetime | None = None,
) -> str:
    """Why this invitation may not be consumed, or "" when it may be.

    Separated from the database write so the decision is testable and so the caller cannot
    accidentally consume first and check afterwards.
    """
    if row is None:
        return "That invitation link is not valid."
    if not hmac.compare_digest(str(row.token_hash or ""), hash_token(raw_token)):
        # Should be unreachable when the row was found BY the hash; checked anyway so that a caller
        # who looks the row up some other way cannot skip verification.
        return "That invitation link is not valid."
    if row.consumed_at is not None:
        return "That invitation has already been used."
    if row.revoked_at is not None:
        return "That invitation was cancelled by your teacher. Ask them for a new one."
    moment = now or datetime.now(timezone.utc)
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= moment:
        return "That invitation has expired. Ask your teacher for a new one."
    if not str(accepting_auth_user_id or "").strip():
        return "Sign in to accept this invitation."
    return ""


def may_consume(
    row: InviteRow | None,
    raw_token: str,
    *,
    accepting_auth_user_id: str = "",
    now: datetime | None = None,
) -> bool:
    return not consumption_refusal(
        row, raw_token, accepting_auth_user_id=accepting_auth_user_id, now=now
    )


#: The enrollment a consumed invitation creates. Note `status`: accepting is not consenting.
def enrollment_row_for(row: InviteRow, student_member_id: str) -> dict:
    return {
        "teacher_member_id": row.teacher_member_id,
        "student_member_id": student_member_id,
        "org_id": row.org_id,
        "status": "invited",
        "scope": {
            "assignments_only": True,
            "full_practice_history": False,
            "recordings": "on_submission",
        },
    }


__all__ = [
    "DEFAULT_TTL_HOURS",
    "InviteError",
    "InviteRow",
    "MAX_TTL_HOURS",
    "MIN_TTL_HOURS",
    "MintedInvite",
    "consumption_refusal",
    "enrollment_row_for",
    "hash_email",
    "hash_token",
    "invite_link",
    "is_plausible_email",
    "may_consume",
    "mint_invite",
    "normalize_email",
    "token_from_link_params",
]
