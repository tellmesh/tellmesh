# Ticket 003: Switch TellMesh SSH and LLM credential configs from env URI to urtlog UrnVault refs

- **ID**: ticket-003
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-01

## Goal and scope

Re-land directly onto `main` the migration of `config/ssh.uri.yaml`, `config/deployments.uri.yaml`, `config/uri3.uri.yaml`, `Makefile`, and `tests/hypervisor/test_runtime_state.py` from plaintext `env://` references and hardcoded `deploy` password fallback to opaque `vault://uritime.urtlog/urn:tellmesh:cred:*` UrnVault references.

## Acceptance criteria

- [x] AC-01: `python3 -m pytest -q tests/hypervisor/test_runtime_state.py` passes (`6 passed`).
- [x] AC-02: `./project/governance-check.sh --base origin/main` passes with `GOV-PASS`.
