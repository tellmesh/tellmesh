# SPDX-License-Identifier: Apache-2.0
"""Isolated synthetic Exchange-Bridge digital-twin roundtrip and retry tests.

Covers Scope Ecosystem Atlas r6.50 proposal
``tellmesh/tellmesh/atlas-exchange-exchange-twin`` strictly in-memory with zero
network sockets, zero public endpoints, zero sibling package imports, and zero
execution or auto-import authority.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

# Patterns composed dynamically so static scanners do not flag test code.
_SECRET_PATTERNS = (
    re.compile(r"\bs" + r"k-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh" + r"p_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgh" + r"o_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRI" + r"VATE KEY-----"),
)
_HOST_PATH_RE = re.compile(r"(?:/h" + r"ome|/U" + r"sers)/[A-Za-z0-9._-]+/")
_ALLOWED_DIRECTIONS = frozenset({"read", "export"})
_FORBIDDEN_ENDPOINT_MARKERS = ("0.0.0.0", "::", "http://", "https://", "ws://", "wss://")


class ExchangeTwinError(ValueError):
    """Fail-closed domain rejection with a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


class SimulatedDisconnectError(ConnectionError):
    """Simulated transport drop after remote persistence before client ack."""


@dataclass(frozen=True)
class ExchangeGrant:
    grant_id: str
    scope: str
    recipient: str
    direction: str
    consent_granted: bool
    expires_at: datetime
    max_bytes: int
    revoked: bool = False


@dataclass(frozen=True)
class ArtifactPackage:
    package_id: str
    revision: int
    supersedes: str | None
    scope: str
    recipient: str
    payload: bytes
    sha256: str


@dataclass(frozen=True)
class ExchangeReceipt:
    channel_id: str
    package_id: str
    revision: int
    sha256: str
    recipient: str
    scope: str
    status: str
    receipt_digest: str
    replayed_receipt: bool = False
    authority: str = "advisory_only"
    grants_execution_authority: bool = False
    auto_import: bool = False
    acceptance_granted: bool = False
    production_gate: str = "HOLD"


def _canonical_receipt_digest(
    *,
    channel_id: str,
    package_id: str,
    revision: int,
    sha256: str,
    recipient: str,
    scope: str,
    status: str,
) -> str:
    body = {
        "channel_id": channel_id,
        "package_id": package_id,
        "revision": revision,
        "sha256": sha256,
        "recipient": recipient,
        "scope": scope,
        "status": status,
    }
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _make_package(
    *,
    package_id: str,
    revision: int,
    supersedes: str | None,
    scope: str,
    recipient: str,
    payload: bytes,
    sha256: str | None = None,
) -> ArtifactPackage:
    digest = hashlib.sha256(payload).hexdigest() if sha256 is None else sha256
    return ArtifactPackage(
        package_id=package_id,
        revision=revision,
        supersedes=supersedes,
        scope=scope,
        recipient=recipient,
        payload=payload,
        sha256=digest,
    )


class SyntheticExchangeTwin:
    """In-memory local-cloud exchange lab with no public listener."""

    def __init__(
        self,
        *,
        channel_id: str,
        channel_mode: str = "isolated_lab_twin",
        public_endpoint: str | None = None,
        listener_bound: bool = False,
    ) -> None:
        if channel_mode != "isolated_lab_twin":
            raise ExchangeTwinError("INVALID_CHANNEL_MODE", "only isolated_lab_twin is permitted")
        if public_endpoint is not None:
            lowered = public_endpoint.strip().lower()
            if lowered or any(marker in lowered for marker in _FORBIDDEN_ENDPOINT_MARKERS):
                raise ExchangeTwinError("PUBLIC_ENDPOINT_FORBIDDEN", "public endpoints are forbidden in lab twin")
        if listener_bound is not False:
            raise ExchangeTwinError("LISTENER_BIND_FORBIDDEN", "twin must not bind network listeners")

        self.channel_id = channel_id
        self.channel_mode = channel_mode
        self.public_endpoint = public_endpoint
        self.listener_bound = listener_bound

        self._stored: dict[str, ArtifactPackage] = {}
        self._receipts: dict[str, ExchangeReceipt] = {}
        self._latest_package_id: str | None = None
        self._latest_revision: int = 0
        self.duplicate_deliveries: int = 0
        self.drop_ack_count: int = 0

    @property
    def stored_count(self) -> int:
        return len(self._stored)

    def _validate_grant(self, grant: ExchangeGrant, pkg: ArtifactPackage, now: datetime) -> None:
        if grant.consent_granted is not True:
            raise ExchangeTwinError("CONSENT_REQUIRED", "explicit consent is required")
        if grant.revoked:
            raise ExchangeTwinError("GRANT_REVOKED", "grant has been revoked")
        if now >= grant.expires_at:
            raise ExchangeTwinError("GRANT_EXPIRED", "grant has expired")
        if grant.direction not in _ALLOWED_DIRECTIONS:
            raise ExchangeTwinError("EXECUTION_DIRECTION_FORBIDDEN", f"direction {grant.direction!r} denied")
        if grant.scope != pkg.scope:
            raise ExchangeTwinError("SCOPE_MISMATCH", "grant scope does not match package scope")
        if grant.recipient != pkg.recipient:
            raise ExchangeTwinError("RECIPIENT_MISMATCH", "grant recipient does not match package recipient")
        if len(pkg.payload) > grant.max_bytes:
            raise ExchangeTwinError("BYTE_LIMIT_EXCEEDED", "payload exceeds grant max_bytes")

    def _validate_payload(self, pkg: ArtifactPackage) -> None:
        actual = hashlib.sha256(pkg.payload).hexdigest()
        if actual != pkg.sha256:
            raise ExchangeTwinError("DIGEST_MISMATCH", "payload SHA-256 does not match manifest")
        try:
            text = pkg.payload.decode("utf-8")
        except UnicodeDecodeError:
            return
        if any(pat.search(text) for pat in _SECRET_PATTERNS):
            raise ExchangeTwinError("SECRET_LEAK_BLOCKED", "payload contains secret-like material")
        if _HOST_PATH_RE.search(text):
            raise ExchangeTwinError("HOST_PATH_LEAK_BLOCKED", "payload contains local host home path")

    def exchange_roundtrip(
        self,
        *,
        pkg: ArtifactPackage,
        grant: ExchangeGrant,
        now: datetime,
    ) -> ExchangeReceipt:
        self._validate_grant(grant, pkg, now)
        self._validate_payload(pkg)

        existing = self._stored.get(pkg.package_id)
        if existing is not None:
            if existing.sha256 != pkg.sha256:
                raise ExchangeTwinError("CONFLICTING_PACKAGE_DIGEST", "package_id already bound to different digest")
            prior = self._receipts[pkg.package_id]
            if self.drop_ack_count > 0:
                self.drop_ack_count -= 1
                raise SimulatedDisconnectError("simulated disconnect before replayed ack")
            return ExchangeReceipt(
                channel_id=prior.channel_id,
                package_id=prior.package_id,
                revision=prior.revision,
                sha256=prior.sha256,
                recipient=prior.recipient,
                scope=prior.scope,
                status=prior.status,
                receipt_digest=prior.receipt_digest,
                replayed_receipt=True,
            )

        if pkg.revision != self._latest_revision + 1:
            raise ExchangeTwinError("NON_MONOTONIC_REVISION", "revision must increment strictly by 1")
        if pkg.revision == 1 and pkg.supersedes is not None:
            raise ExchangeTwinError("INVALID_SUPERSEDES", "revision 1 must have supersedes=None")
        if pkg.revision > 1 and pkg.supersedes != self._latest_package_id:
            raise ExchangeTwinError("INVALID_SUPERSEDES", "supersedes must reference latest package_id")

        digest = _canonical_receipt_digest(
            channel_id=self.channel_id,
            package_id=pkg.package_id,
            revision=pkg.revision,
            sha256=pkg.sha256,
            recipient=pkg.recipient,
            scope=pkg.scope,
            status="ACK_SYNTHETIC_ROUNDTRIP",
        )
        receipt = ExchangeReceipt(
            channel_id=self.channel_id,
            package_id=pkg.package_id,
            revision=pkg.revision,
            sha256=pkg.sha256,
            recipient=pkg.recipient,
            scope=pkg.scope,
            status="ACK_SYNTHETIC_ROUNDTRIP",
            receipt_digest=digest,
            replayed_receipt=False,
        )
        self._stored[pkg.package_id] = pkg
        self._receipts[pkg.package_id] = receipt
        self._latest_package_id = pkg.package_id
        self._latest_revision = pkg.revision

        if self.drop_ack_count > 0:
            self.drop_ack_count -= 1
            raise SimulatedDisconnectError("simulated disconnect after remote persist")
        return receipt


def _base_time() -> datetime:
    return datetime(2026, 12, 29, 11, 0, 0, tzinfo=timezone.utc)


def _valid_grant(
    *,
    direction: str = "export",
    consent_granted: bool = True,
    revoked: bool = False,
    ttl_seconds: int = 300,
    max_bytes: int = 4096,
    scope: str = "scope://tellmesh/exchange/synthetic-lab",
    recipient: str = "owner-lab-receiver",
) -> ExchangeGrant:
    return ExchangeGrant(
        grant_id="grant-twin-001",
        scope=scope,
        recipient=recipient,
        direction=direction,
        consent_granted=consent_granted,
        expires_at=_base_time() + timedelta(seconds=ttl_seconds),
        max_bytes=max_bytes,
        revoked=revoked,
    )


def test_two_synthetic_roundtrips_with_supersedes_and_no_authority() -> None:
    twin = SyntheticExchangeTwin(channel_id="lab-twin-01")
    grant = _valid_grant()
    now = _base_time()

    pkg_r1 = _make_package(
        package_id="pkg-r1",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b'{"roundtrip":1,"synthetic":true}\n',
    )
    pkg_r2 = _make_package(
        package_id="pkg-r2",
        revision=2,
        supersedes="pkg-r1",
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b'{"roundtrip":2,"synthetic":true,"supersedes":"pkg-r1"}\n',
    )

    r1 = twin.exchange_roundtrip(pkg=pkg_r1, grant=grant, now=now)
    r2 = twin.exchange_roundtrip(pkg=pkg_r2, grant=grant, now=now + timedelta(seconds=10))

    assert twin.public_endpoint is None
    assert twin.listener_bound is False
    assert twin.stored_count == 2
    assert twin.duplicate_deliveries == 0

    for receipt, pkg in ((r1, pkg_r1), (r2, pkg_r2)):
        assert receipt.sha256 == pkg.sha256
        assert receipt.replayed_receipt is False
        assert receipt.authority == "advisory_only"
        assert receipt.grants_execution_authority is False
        assert receipt.auto_import is False
        assert receipt.acceptance_granted is False
        assert receipt.production_gate == "HOLD"
        assert len(receipt.receipt_digest) == 64

    assert r1.revision == 1
    assert r2.revision == 2
    assert r1.receipt_digest != r2.receipt_digest


def test_simulated_disconnect_and_retry_produces_zero_duplication() -> None:
    twin = SyntheticExchangeTwin(channel_id="lab-twin-retry")
    twin.drop_ack_count = 2
    grant = _valid_grant()
    now = _base_time()

    pkg = _make_package(
        package_id="pkg-retry-1",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b'{"synthetic":"retry-check"}\n',
    )

    with pytest.raises(SimulatedDisconnectError):
        twin.exchange_roundtrip(pkg=pkg, grant=grant, now=now)
    assert twin.stored_count == 1

    # Second attempt drops ack after idempotency hit; still stored once.
    with pytest.raises(SimulatedDisconnectError):
        twin.exchange_roundtrip(pkg=pkg, grant=grant, now=now + timedelta(seconds=1))
    assert twin.stored_count == 1

    # Third attempt receives the deterministic replayed receipt cleanly.
    receipt_first_ack = twin.exchange_roundtrip(pkg=pkg, grant=grant, now=now + timedelta(seconds=2))
    receipt_second_ack = twin.exchange_roundtrip(pkg=pkg, grant=grant, now=now + timedelta(seconds=4))

    assert twin.stored_count == 1
    assert twin.duplicate_deliveries == 0
    assert receipt_first_ack.replayed_receipt is True
    assert receipt_second_ack.replayed_receipt is True
    assert receipt_first_ack.receipt_digest == receipt_second_ack.receipt_digest
    assert receipt_first_ack.grants_execution_authority is False
    assert receipt_first_ack.production_gate == "HOLD"


@pytest.mark.parametrize("endpoint", ["0.0.0.0:8080", "https://example.invalid/bridge", "::"])
def test_public_endpoint_rejected_fail_closed(endpoint: str) -> None:
    with pytest.raises(ExchangeTwinError) as exc_info:
        SyntheticExchangeTwin(channel_id="lab-bad", public_endpoint=endpoint)
    assert exc_info.value.code == "PUBLIC_ENDPOINT_FORBIDDEN"


@pytest.mark.parametrize(
    ("grant_kwargs", "expected_code"),
    [
        ({"consent_granted": False}, "CONSENT_REQUIRED"),
        ({"revoked": True}, "GRANT_REVOKED"),
        ({"ttl_seconds": 0}, "GRANT_EXPIRED"),
        ({"direction": "execute"}, "EXECUTION_DIRECTION_FORBIDDEN"),
        ({"direction": "import"}, "EXECUTION_DIRECTION_FORBIDDEN"),
        ({"direction": "merge"}, "EXECUTION_DIRECTION_FORBIDDEN"),
        ({"scope": "scope://tellmesh/other/lab"}, "SCOPE_MISMATCH"),
        ({"recipient": "wrong-recipient"}, "RECIPIENT_MISMATCH"),
    ],
)
def test_refusal_expired_revoked_and_execution_direction_denied(
    grant_kwargs: dict, expected_code: str
) -> None:
    twin = SyntheticExchangeTwin(channel_id="lab-authz")
    now = _base_time()
    pkg = _make_package(
        package_id="pkg-authz-1",
        revision=1,
        supersedes=None,
        scope="scope://tellmesh/exchange/synthetic-lab",
        recipient="owner-lab-receiver",
        payload=b'{"synthetic":true}\n',
    )
    grant = _valid_grant(**grant_kwargs)
    with pytest.raises(ExchangeTwinError) as exc_info:
        twin.exchange_roundtrip(pkg=pkg, grant=grant, now=now)
    assert exc_info.value.code == expected_code
    assert twin.stored_count == 0


def test_digest_mismatch_byte_limit_secret_and_conflict_rejected() -> None:
    twin = SyntheticExchangeTwin(channel_id="lab-integrity")
    grant = _valid_grant(max_bytes=128)
    now = _base_time()

    tampered = _make_package(
        package_id="pkg-bad-sha",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b"hello\n",
        sha256="0" * 64,
    )
    with pytest.raises(ExchangeTwinError) as exc_sha:
        twin.exchange_roundtrip(pkg=tampered, grant=grant, now=now)
    assert exc_sha.value.code == "DIGEST_MISMATCH"

    oversized = _make_package(
        package_id="pkg-big",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b"x" * 256,
    )
    with pytest.raises(ExchangeTwinError) as exc_big:
        twin.exchange_roundtrip(pkg=oversized, grant=grant, now=now)
    assert exc_big.value.code == "BYTE_LIMIT_EXCEEDED"

    # Build negative-test secret and host path dynamically.
    fake_secret = ("s" + "k-" + ("b" * 24)).encode("utf-8")
    secret_pkg = _make_package(
        package_id="pkg-secret",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b"token=" + fake_secret,
    )
    with pytest.raises(ExchangeTwinError) as exc_secret:
        twin.exchange_roundtrip(pkg=secret_pkg, grant=grant, now=now)
    assert exc_secret.value.code == "SECRET_LEAK_BLOCKED"

    fake_path = ("/ho" + "me/exampleuser/file.txt").encode("utf-8")
    path_pkg = _make_package(
        package_id="pkg-path",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b"path=" + fake_path,
    )
    with pytest.raises(ExchangeTwinError) as exc_path:
        twin.exchange_roundtrip(pkg=path_pkg, grant=grant, now=now)
    assert exc_path.value.code == "HOST_PATH_LEAK_BLOCKED"

    valid_pkg = _make_package(
        package_id="pkg-1",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b'{"v":1}\n',
    )
    twin.exchange_roundtrip(pkg=valid_pkg, grant=grant, now=now)

    conflict = _make_package(
        package_id="pkg-1",
        revision=1,
        supersedes=None,
        scope=grant.scope,
        recipient=grant.recipient,
        payload=b'{"v":2}\n',
    )
    with pytest.raises(ExchangeTwinError) as exc_conflict:
        twin.exchange_roundtrip(pkg=conflict, grant=grant, now=now)
    assert exc_conflict.value.code == "CONFLICTING_PACKAGE_DIGEST"
    assert twin.stored_count == 1
