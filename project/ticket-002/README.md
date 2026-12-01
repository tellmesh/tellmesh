# Ticket 002: Switch TellMesh SSH and LLM credential configs from env URI to urtlog UrnVault refs

- **ID**: ticket-002
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-01

## Goal and scope

Update `config/ssh.uri.yaml`, `config/deployments.uri.yaml`, `config/uri3.uri.yaml`, `Makefile`, and `tests/hypervisor/test_runtime_state.py` to reference credentials via opaque `vault://uritime.urtlog/urn:tellmesh:cred:*` URIs backed by URTLog `UrnVault` and remove the hardcoded `deploy` password fallback from `Makefile`.

## Acceptance criteria

- [x] AC-01: `python3 -m pytest -q tests/hypervisor/test_runtime_state.py` passes (`6 passed`).
- [x] AC-02: `./project/governance-check.sh --base <ticket-001>` passes with `GOV-PASS`.
