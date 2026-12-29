# Ticket 010: Add synthetic multi-contractor coordination room consent and isolation tests

- **ID**: ticket-010
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Add strictly in-memory synthetic boundary tests
(`tests/exchange/test_coordination_room_consent.py`) covering the multi-contractor
coordination room rules from Atlas r6.55 `FABLESS-INTEGRATIONS.md` (zero network
sockets, zero public endpoints, zero sibling imports, zero execution or
auto-import authority).

Authorization: `SESSION_EXECUTION_AUTHORIZATION` (user continuation request
for Atlas r6.55 using `cotutorial` for operational tasks).

## Acceptance criteria

- [ ] AC-01: `tests/exchange/test_coordination_room_consent.py` enforces invitation consent/revocation/expiry, `channel://`-only link references, contractor-to-contractor quote isolation, zero automatic recording without unanimous consent, separation of `DECLARATION`/`SCHEDULE_PROPOSAL` from `ORDER_ACCEPTANCE`, dynamic secret/PII/PAN/medical-data rejection, and idempotent replay vs conflicting `event_id`.
- [ ] AC-02: Both `tests/exchange/test_coordination_room_consent.py` and `tests/exchange/test_exchange_twin.py` pass under pytest with zero failures.
- [ ] AC-03: `./project/governance-check.sh` reports `GOV-PASS` with 0 errors and 0 warnings.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
