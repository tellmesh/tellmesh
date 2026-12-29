# Ticket 009: Add isolated synthetic exchange-bridge digital twin roundtrip and retry tests

- **ID**: ticket-009
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user request `kontynuuj` continuing Scope Ecosystem Atlas r6.50)

## Goal and scope

Implement isolated, zero-network synthetic digital-twin verification tests
(`tests/exchange/__init__.py`, `tests/exchange/test_exchange_twin.py`) for
Scope Ecosystem Atlas r6.50 proposal
`tellmesh/tellmesh/atlas-exchange-exchange-twin`.

The synthetic harness verifies the `Exchange-Bridge` (`PLAN.md` / `RUNBOOK.md`)
contract invariants without exposing any public endpoint, importing sibling
packages, or granting execution/import authority:

1. Two consecutive synthetic roundtrips with monotonic `revision` / `supersedes` chaining.
2. Simulated disconnect after remote persistence followed by idempotent retries with zero duplication (`stored_count == 1`, `duplicate_deliveries == 0`, identical `receipt_digest`).
3. Fail-closed rejection of public endpoints (`0.0.0.0`, `::`, `http://`, `https://`).
4. Separation of `read` / `export` from `execute` / `import` / `merge`, plus refusal on missing consent, expired grant, revoked grant, scope/recipient mismatch.
5. Content integrity (`DIGEST_MISMATCH`), byte limit, secret/host-path hygiene, and conflicting package digest rejection.

## Acceptance criteria

- [ ] AC-01: Two synthetic roundtrips succeed with monotonic `supersedes` chaining, `public_endpoint is None`, `grants_execution_authority is False`, `auto_import is False`, `production_gate == "HOLD"`.
- [ ] AC-02: Simulated disconnect and retry produces `stored_count == 1`, `duplicate_deliveries == 0`, and identical `receipt_digest` with `replayed_receipt=True`.
- [ ] AC-03: Public endpoints, missing/expired/revoked grants, execution directions, digest mismatches, oversized payloads, secret/host-path leaks, and conflicting digests fail closed.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
