# Ticket 006: Enforce TellMesh hub resource-access catalog v1 contract in architecture gate

- **ID**: ticket-006
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-01

## Goal and scope

Add `tests/architecture/test_resource_access_catalog_contract.py` so TellMesh's `Architecture gate` and `Full test suite` CI jobs continuously verify that `uri3 doctor --export-resource-access` / `export_tellmesh_resource_access_catalog()` produces a `wellmanifest.resource-access-catalog/v1` document covering TellMesh's `vault://` credential references, agent service endpoints (`service-access/v1` detailRefs), contract data sources, and `sync_tellmesh_catalog_to_urtlog()` behavior.

## Acceptance criteria

- [x] AC-01: `test_tellmesh_hub_resource_access_catalog_contract` passes against `run_doctor(export_resource_access=True)` and validates against `wellmanifest/account-runtime` `resource_access_conformance.py`.
- [x] AC-02: `test_tellmesh_hub_catalog_syncs_to_urtlog_registry` passes deterministically in both local and CI environments.
- [x] AC-03: Targeted architecture tests and `./project/governance-check.sh --base origin/main` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 44 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
