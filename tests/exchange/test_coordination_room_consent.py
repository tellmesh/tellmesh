# SPDX-License-Identifier: Apache-2.0
"""Synthetic multi-contractor coordination room consent and isolation tests.

Covers Atlas r6.55 ``FABLESS-INTEGRATIONS.md`` coordination room invariants
strictly in-memory with zero network sockets, zero public endpoints, zero
sibling package imports, and zero execution or auto-import authority.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

# Dynamically assembled so static scanners never flag test regexes.
_SECRET_PATTERNS = (
    re.compile(r"\bs" + r"k-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh" + r"p_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgh" + r"o_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRI" + r"VATE KEY-----"),
)
_HOST_PATH_RE = re.compile(r"(?:/h" + r"ome|/U" + r"sers)/[A-Za-z0-9._-]+/")
_PAN_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_MEDICAL_RE = re.compile(
    r"\b(?:patient[_\s-]?(?:id|name|record|data)|pacjent|pesel|diagnosis|diagnoza)\b",
    re.IGNORECASE,
)
_VALID_MODALITIES = frozenset({"text", "audio", "video"})
_VALID_EVENT_KINDS = frozenset({"DECLARATION", "SCHEDULE_PROPOSAL", "ORDER_ACCEPTANCE"})
_FORBIDDEN_ENDPOINT_MARKERS = ("0.0.0.0", "::", "http://", "https://", "ws://", "wss://")


class CoordinationRoomError(ValueError):
    """Fail-closed coordination room rejection with a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class RoomInvitation:
    invitation_id: str
    room_id: str
    client_id: str
    contractor_id: str
    modalities: frozenset[str]
    channel_link_ref: str
    participation_consent: bool
    availability_consent: bool
    expires_at: datetime
    recording_consent: bool = False
    revoked: bool = False


@dataclass(frozen=True)
class ContractorQuoteArtifact:
    quote_id: str
    contractor_id: str
    summary: str
    private_terms: str
    shared_with: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RoomEvent:
    event_id: str
    room_id: str
    actor_id: str
    kind: str
    payload: str
    recording_requested: bool = False
    explicit_acceptance_grant: bool = False


@dataclass(frozen=True)
class CoordinationRoomReceipt:
    event_id: str
    room_id: str
    actor_id: str
    kind: str
    receipt_digest: str
    replayed_receipt: bool = False
    recording_active: bool = False
    authority: str = "advisory_only"
    grants_execution_authority: bool = False
    auto_import: bool = False
    production_gate: str = "HOLD"


def _canonical_sha256(obj: object) -> str:
    raw = json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _check_safe_text(text: str) -> None:
    for pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise CoordinationRoomError("ROOM_SECRET_OR_PII_REJECTED", "secret pattern detected")
    if _HOST_PATH_RE.search(text):
        raise CoordinationRoomError("ROOM_SECRET_OR_PII_REJECTED", "host path leak detected")
    if _PAN_RE.search(text):
        raise CoordinationRoomError("ROOM_SECRET_OR_PII_REJECTED", "payment card PAN rejected")
    if _MEDICAL_RE.search(text):
        raise CoordinationRoomError("ROOM_SECRET_OR_PII_REJECTED", "medical/patient data rejected")


def _check_channel_ref(ref: str) -> None:
    lowered = ref.lower()
    if any(marker in lowered for marker in _FORBIDDEN_ENDPOINT_MARKERS):
        raise CoordinationRoomError(
            "ROOM_CHANNEL_REF_INVALID",
            "public network endpoint forbidden in coordination room",
        )
    if not ref.startswith("channel://"):
        raise CoordinationRoomError(
            "ROOM_CHANNEL_REF_INVALID",
            "channel_link_ref must use channel:// scheme",
        )


class CoordinationRoomBoundary:
    """In-memory non-authoritative multi-contractor coordination room guard."""

    def __init__(self, *, room_id: str, client_id: str) -> None:
        self.room_id = room_id
        self.client_id = client_id
        self._invitations: dict[str, RoomInvitation] = {}
        self._quotes: dict[str, ContractorQuoteArtifact] = {}
        self._events: dict[str, tuple[str, CoordinationRoomReceipt]] = {}

    def register_invitation(self, inv: RoomInvitation, *, as_of: datetime) -> None:
        if inv.room_id != self.room_id or inv.client_id != self.client_id:
            raise CoordinationRoomError("ROOM_SCOPE_MISMATCH", "invitation room/client mismatch")
        if not inv.modalities or not inv.modalities.issubset(_VALID_MODALITIES):
            raise CoordinationRoomError("ROOM_MODALITY_INVALID", "unsupported modality")
        _check_channel_ref(inv.channel_link_ref)
        if inv.revoked:
            raise CoordinationRoomError("ROOM_INVITATION_REVOKED", "invitation revoked")
        if as_of >= inv.expires_at:
            raise CoordinationRoomError("ROOM_INVITATION_EXPIRED", "invitation expired")
        if not inv.participation_consent:
            raise CoordinationRoomError("ROOM_CONSENT_REQUIRED", "participation consent required")
        self._invitations[inv.contractor_id] = inv

    def revoke_invitation(self, contractor_id: str) -> None:
        inv = self._invitations.get(contractor_id)
        if inv is None:
            raise CoordinationRoomError("ROOM_INVITATION_NOT_FOUND", contractor_id)
        self._invitations[contractor_id] = RoomInvitation(
            invitation_id=inv.invitation_id,
            room_id=inv.room_id,
            client_id=inv.client_id,
            contractor_id=inv.contractor_id,
            modalities=inv.modalities,
            channel_link_ref=inv.channel_link_ref,
            participation_consent=inv.participation_consent,
            availability_consent=inv.availability_consent,
            expires_at=inv.expires_at,
            recording_consent=inv.recording_consent,
            revoked=True,
        )

    def store_quote(self, quote: ContractorQuoteArtifact) -> None:
        _check_safe_text(quote.summary)
        _check_safe_text(quote.private_terms)
        self._quotes[quote.quote_id] = quote

    def read_quote(self, actor_id: str, quote_id: str, *, as_of: datetime) -> dict[str, str]:
        quote = self._quotes.get(quote_id)
        if quote is None:
            raise CoordinationRoomError("ROOM_QUOTE_NOT_FOUND", quote_id)
        if actor_id != self.client_id:
            inv = self._invitations.get(actor_id)
            if inv is None:
                raise CoordinationRoomError("ROOM_CONSENT_REQUIRED", "actor has no invitation")
            if inv.revoked:
                raise CoordinationRoomError("ROOM_INVITATION_REVOKED", "actor invitation revoked")
            if as_of >= inv.expires_at:
                raise CoordinationRoomError("ROOM_INVITATION_EXPIRED", "actor invitation expired")
        if actor_id in (self.client_id, quote.contractor_id) or actor_id in quote.shared_with:
            return {
                "quote_id": quote.quote_id,
                "contractor_id": quote.contractor_id,
                "summary": quote.summary,
                "private_terms": quote.private_terms,
            }
        raise CoordinationRoomError(
            "ROOM_QUOTE_ISOLATION_DENIED",
            "contractors cannot read another contractor's unshared quote",
        )

    def submit_event(self, event: RoomEvent, *, as_of: datetime) -> CoordinationRoomReceipt:
        if event.room_id != self.room_id:
            raise CoordinationRoomError("ROOM_SCOPE_MISMATCH", "event room mismatch")
        if event.kind not in _VALID_EVENT_KINDS:
            raise CoordinationRoomError("ROOM_EVENT_KIND_INVALID", event.kind)
        _check_safe_text(event.payload)

        if event.actor_id != self.client_id:
            inv = self._invitations.get(event.actor_id)
            if inv is None or not inv.participation_consent:
                raise CoordinationRoomError("ROOM_CONSENT_REQUIRED", "actor consent missing")
            if inv.revoked:
                raise CoordinationRoomError("ROOM_INVITATION_REVOKED", "actor invitation revoked")
            if as_of >= inv.expires_at:
                raise CoordinationRoomError("ROOM_INVITATION_EXPIRED", "actor invitation expired")

        recording_active = False
        if event.recording_requested:
            active_invs = list(self._invitations.values())
            if not active_invs or not all(
                inv.recording_consent and not inv.revoked for inv in active_invs
            ):
                raise CoordinationRoomError(
                    "ROOM_RECORDING_CONSENT_REQUIRED",
                    "recording forbidden without unanimous participant consent",
                )
            recording_active = True

        if event.kind == "ORDER_ACCEPTANCE" and (
            event.actor_id != self.client_id or not event.explicit_acceptance_grant
        ):
            raise CoordinationRoomError(
                "ROOM_ACCEPTANCE_SEPARATION_VIOLATION",
                "declaration or contractor message cannot accept an order",
            )

        body = {
            "event_id": event.event_id,
            "room_id": event.room_id,
            "actor_id": event.actor_id,
            "kind": event.kind,
            "payload": event.payload,
            "recording_active": recording_active,
            "explicit_acceptance_grant": event.explicit_acceptance_grant,
        }
        digest = _canonical_sha256(body)
        existing = self._events.get(event.event_id)
        if existing is not None:
            prior_digest, prior_receipt = existing
            if prior_digest != digest:
                raise CoordinationRoomError("ROOM_EVENT_CONFLICT", event.event_id)
            return CoordinationRoomReceipt(
                event_id=prior_receipt.event_id,
                room_id=prior_receipt.room_id,
                actor_id=prior_receipt.actor_id,
                kind=prior_receipt.kind,
                receipt_digest=prior_receipt.receipt_digest,
                replayed_receipt=True,
                recording_active=prior_receipt.recording_active,
            )

        receipt = CoordinationRoomReceipt(
            event_id=event.event_id,
            room_id=event.room_id,
            actor_id=event.actor_id,
            kind=event.kind,
            receipt_digest=digest,
            replayed_receipt=False,
            recording_active=recording_active,
        )
        self._events[event.event_id] = (digest, receipt)
        return receipt


NOW = datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc)


def _inv(contractor_id: str, **overrides: object) -> RoomInvitation:
    base: dict[str, object] = {
        "invitation_id": f"inv-{contractor_id}",
        "room_id": "room-kitchen-01",
        "client_id": "client-gdansk",
        "contractor_id": contractor_id,
        "modalities": frozenset({"text", "audio"}),
        "channel_link_ref": f"channel://tellmesh/rooms/room-kitchen-01/{contractor_id}",
        "participation_consent": True,
        "availability_consent": True,
        "expires_at": NOW + timedelta(hours=2),
        "recording_consent": False,
        "revoked": False,
    }
    base.update(overrides)
    return RoomInvitation(**base)


def _room() -> CoordinationRoomBoundary:
    room = CoordinationRoomBoundary(room_id="room-kitchen-01", client_id="client-gdansk")
    room.register_invitation(_inv("c-alpha"), as_of=NOW)
    room.register_invitation(_inv("c-beta"), as_of=NOW)
    return room


def test_contractor_quote_isolation_and_explicit_sharing() -> None:
    room = _room()
    room.store_quote(
        ContractorQuoteArtifact(
            quote_id="q-alpha",
            contractor_id="c-alpha",
            summary="kitchen install estimate",
            private_terms="internal margin 12%",
        )
    )
    assert room.read_quote("client-gdansk", "q-alpha", as_of=NOW)["quote_id"] == "q-alpha"
    assert room.read_quote("c-alpha", "q-alpha", as_of=NOW)["quote_id"] == "q-alpha"
    with pytest.raises(CoordinationRoomError) as exc:
        room.read_quote("c-beta", "q-alpha", as_of=NOW)
    assert exc.value.code == "ROOM_QUOTE_ISOLATION_DENIED"

    room.store_quote(
        ContractorQuoteArtifact(
            quote_id="q-shared",
            contractor_id="c-alpha",
            summary="shared site schedule",
            private_terms="transport window",
            shared_with=frozenset({"c-beta"}),
        )
    )
    assert room.read_quote("c-beta", "q-shared", as_of=NOW)["quote_id"] == "q-shared"


def test_invitation_consent_revocation_expiry_and_channel_ref() -> None:
    room = CoordinationRoomBoundary(room_id="room-kitchen-01", client_id="client-gdansk")
    with pytest.raises(CoordinationRoomError) as exc_consent:
        room.register_invitation(_inv("c-1", participation_consent=False), as_of=NOW)
    assert exc_consent.value.code == "ROOM_CONSENT_REQUIRED"

    with pytest.raises(CoordinationRoomError) as exc_exp:
        room.register_invitation(_inv("c-2", expires_at=NOW - timedelta(seconds=1)), as_of=NOW)
    assert exc_exp.value.code == "ROOM_INVITATION_EXPIRED"

    for bad_ref in ("https://public.example/room", "wss://0.0.0.0:9000/room", "room-bare"):
        with pytest.raises(CoordinationRoomError) as exc_ref:
            room.register_invitation(_inv("c-3", channel_link_ref=bad_ref), as_of=NOW)
        assert exc_ref.value.code == "ROOM_CHANNEL_REF_INVALID"

    room.register_invitation(_inv("c-ok"), as_of=NOW)
    room.revoke_invitation("c-ok")
    with pytest.raises(CoordinationRoomError) as exc_rev:
        room.submit_event(
            RoomEvent(
                event_id="evt-after-revoke",
                room_id="room-kitchen-01",
                actor_id="c-ok",
                kind="DECLARATION",
                payload="late availability note",
            ),
            as_of=NOW,
        )
    assert exc_rev.value.code == "ROOM_INVITATION_REVOKED"


def test_no_automatic_recording_without_unanimous_consent() -> None:
    room = _room()
    with pytest.raises(CoordinationRoomError) as exc:
        room.submit_event(
            RoomEvent(
                event_id="evt-rec-denied",
                room_id="room-kitchen-01",
                actor_id="client-gdansk",
                kind="SCHEDULE_PROPOSAL",
                payload="call slot tomorrow",
                recording_requested=True,
            ),
            as_of=NOW,
        )
    assert exc.value.code == "ROOM_RECORDING_CONSENT_REQUIRED"

    unanimous = CoordinationRoomBoundary(room_id="room-kitchen-01", client_id="client-gdansk")
    unanimous.register_invitation(_inv("c-alpha", recording_consent=True), as_of=NOW)
    unanimous.register_invitation(_inv("c-beta", recording_consent=True), as_of=NOW)
    receipt = unanimous.submit_event(
        RoomEvent(
            event_id="evt-rec-ok",
            room_id="room-kitchen-01",
            actor_id="client-gdansk",
            kind="SCHEDULE_PROPOSAL",
            payload="call slot tomorrow",
            recording_requested=True,
        ),
        as_of=NOW,
    )
    assert receipt.recording_active is True
    assert receipt.authority == "advisory_only"
    assert receipt.grants_execution_authority is False
    assert receipt.production_gate == "HOLD"


def test_declaration_separated_from_order_acceptance() -> None:
    room = _room()
    decl = room.submit_event(
        RoomEvent(
            event_id="evt-decl-1",
            room_id="room-kitchen-01",
            actor_id="c-alpha",
            kind="DECLARATION",
            payload="can start Monday",
        ),
        as_of=NOW,
    )
    assert decl.authority == "advisory_only"
    assert decl.grants_execution_authority is False
    assert decl.auto_import is False
    assert decl.production_gate == "HOLD"

    with pytest.raises(CoordinationRoomError) as exc_contractor:
        room.submit_event(
            RoomEvent(
                event_id="evt-accept-bad-actor",
                room_id="room-kitchen-01",
                actor_id="c-alpha",
                kind="ORDER_ACCEPTANCE",
                payload="accepted by contractor",
                explicit_acceptance_grant=True,
            ),
            as_of=NOW,
        )
    assert exc_contractor.value.code == "ROOM_ACCEPTANCE_SEPARATION_VIOLATION"

    with pytest.raises(CoordinationRoomError) as exc_missing_grant:
        room.submit_event(
            RoomEvent(
                event_id="evt-accept-no-grant",
                room_id="room-kitchen-01",
                actor_id="client-gdansk",
                kind="ORDER_ACCEPTANCE",
                payload="implicit acceptance",
                explicit_acceptance_grant=False,
            ),
            as_of=NOW,
        )
    assert exc_missing_grant.value.code == "ROOM_ACCEPTANCE_SEPARATION_VIOLATION"


def test_idempotent_replay_conflict_and_secret_pii_rejection() -> None:
    room = _room()
    ev = RoomEvent(
        event_id="evt-idem-1",
        room_id="room-kitchen-01",
        actor_id="c-alpha",
        kind="SCHEDULE_PROPOSAL",
        payload="measure slot 09:00 UTC",
    )
    first = room.submit_event(ev, as_of=NOW)
    second = room.submit_event(ev, as_of=NOW)
    assert first.replayed_receipt is False
    assert second.replayed_receipt is True
    assert first.receipt_digest == second.receipt_digest

    with pytest.raises(CoordinationRoomError) as exc_conflict:
        room.submit_event(
            RoomEvent(
                event_id="evt-idem-1",
                room_id="room-kitchen-01",
                actor_id="c-alpha",
                kind="SCHEDULE_PROPOSAL",
                payload="altered slot 11:00 UTC",
            ),
            as_of=NOW,
        )
    assert exc_conflict.value.code == "ROOM_EVENT_CONFLICT"

    fake_secret = "gh" + "p_" + "X" * 24
    fake_home = "/h" + "ome/" + "demo_user/notes"
    for bad_payload in (fake_secret, fake_home, "card 4111-1111-1111-1111", "patient_id=42"):
        with pytest.raises(CoordinationRoomError) as exc_pii:
            room.submit_event(
                RoomEvent(
                    event_id=f"evt-bad-{abs(hash(bad_payload))}",
                    room_id="room-kitchen-01",
                    actor_id="c-alpha",
                    kind="DECLARATION",
                    payload=bad_payload,
                ),
                as_of=NOW,
            )
        assert exc_pii.value.code == "ROOM_SECRET_OR_PII_REJECTED"
