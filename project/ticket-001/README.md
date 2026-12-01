# Ticket 001: Adopt wellmanifest new-project 0.20.168 governance standard

- **ID**: ticket-001
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-01

## Goal and scope

Migrate legacy Wellman scaffold in `tellmesh/tellmesh` to `wellmanifest/new-project` `0.20.168` (`b7d2de9ad8d1e993262d99cd92d89dfede23a116`), declare `application.ownedPaths` for TellMesh configs, domains, Makefile, and packages, set `docker.required = true` and pin `Dockerfile` base image digest, and enable `-p wellmanifest_governance` + `[tool.wellmanifest]` in `pyproject.toml`.

## Acceptance criteria

- [x] AC-01: `./project/governance-check.sh --base origin/main` passes with `GOV-PASS`.
- [x] AC-02: `python3 -m pytest -q tests/hypervisor/test_runtime_state.py` passes with governance plugin enabled.
