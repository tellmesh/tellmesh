# Ticket 004: Fix tellmesh CI workflow for sibling repos and docker smoke

- **ID**: ticket-004
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-01

## Goal and scope

Update `.github/workflows/ci.yml` to clone public `tellmesh/*` sibling repositories referenced by `pyproject.toml`, `Makefile`, and `www/Dockerfile`, invoke `../resource-agent-hypervisor/scripts/ci/architecture_gate.sh`, run `pytest` with `-p no:wellmanifest_governance`, run `www-docs-check` with `HYPERVISOR_WWW_DIR`, run `tests/examples -m "not real"`, and execute `test_monitor_url.py` / `test_monitor_landing.py` inside `WWW Docker smoke` while `hypervisor-www-chat` is running on `localhost:8788`.

## Acceptance criteria

- [x] AC-01: GitHub Actions `.github/workflows/ci.yml` defines clean syntax and preserves the 4 job names (`Architecture gate`, `Full test suite`, `Examples integration`, `WWW Docker smoke`).
- [x] AC-02: `./project/governance-check.sh --base origin/main` passes with `GOV-PASS`.
