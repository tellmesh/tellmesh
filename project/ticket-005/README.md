# Ticket 005: Fix examples docs regeneration and uv.lock editable path rewrite in CI

- **ID**: ticket-005
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-01

## Goal and scope

Fix the remaining two failures in `.github/workflows/ci.yml`:
1. In `Full test suite`, remove stale `examples/21_touri_voice/*.egg-info` artifacts and regenerate `../www/docs/examples.html` via `uv run python3 ../www/scripts/build_examples_docs.py` so `test_build_examples_docs_script` and `make www-docs-check` pass deterministically.
2. In `WWW Docker smoke`, rewrite `editable = "../` to `editable = "tellmesh/` in `uv.lock` alongside `www/Dockerfile`'s `path = "../` rewrite so `docker compose -f www/docker-compose.yml build` completes `uv sync --frozen --no-dev --extra server`.

## Acceptance criteria

- [x] AC-01: `.github/workflows/ci.yml` passes YAML validation and `./project/governance-check.sh --base origin/main` passes with `GOV-PASS`.
- [ ] AC-02: All 4 CI jobs (`Architecture gate`, `Full test suite`, `WWW Docker smoke`, `Examples integration`) complete with `SUCCESS` on GitHub Actions.
