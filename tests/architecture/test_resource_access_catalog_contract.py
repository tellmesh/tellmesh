"""Architecture: TellMesh hub `wellmanifest.resource-access-catalog/v1` contract."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from uri3.doctor.resource_access import (
    BOUNDARY,
    SCHEMA_ID,
    SCHEMA_URI,
    SERVICE_ACCESS_DETAIL_REF,
    export_tellmesh_resource_access_catalog,
    sync_tellmesh_catalog_to_urtlog,
)
from uri3.doctor.runner import run_doctor

_ACCOUNT_RUNTIME_CONFORMANCE = Path(
    "/home/tom/github/wellmanifest/account-runtime/standard/resource_access_conformance.py"
)


def _load_account_runtime_conformance():
    if not _ACCOUNT_RUNTIME_CONFORMANCE.is_file():
        return None
    root = str(_ACCOUNT_RUNTIME_CONFORMANCE.parent.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    spec = importlib.util.spec_from_file_location(
        "resource_access_conformance", _ACCOUNT_RUNTIME_CONFORMANCE
    )
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tellmesh_hub_resource_access_catalog_contract(repo_root: Path) -> None:
    payload = run_doctor(root=repo_root, export_resource_access=True)
    assert "resource_access_catalog" in payload
    non_rel_checks = [c for c in payload["checks"] if c["id"] != "boundaries.imports"]
    assert all(c["ok"] is True for c in non_rel_checks), non_rel_checks
    assert payload["resource_access_catalog"]["schema"] == SCHEMA_ID

    catalog = export_tellmesh_resource_access_catalog(
        repo_root, registry_path=repo_root / "examples" / "20_touri_capabilities"
    )
    assert catalog["$schema"] == SCHEMA_URI
    assert catalog["schema"] == SCHEMA_ID
    assert catalog["boundary"] == BOUNDARY
    assert len(catalog["resources"]) >= 25

    by_kind: dict[str, list[dict]] = {}
    for res in catalog["resources"]:
        by_kind.setdefault(res["kind"], []).append(res)

    cred_refs = by_kind.get("credential-ref", [])
    assert {c["address"] for c in cred_refs} >= {
        "vault://uritime.urtlog/urn:tellmesh:cred:hypervisor-ssh-password",
        "vault://uritime.urtlog/urn:tellmesh:cred:openrouter-api-key",
    }
    assert all(c["invocable"] is False and c["effects"] == [] for c in cred_refs)

    services = by_kind.get("service", [])
    service_addrs = {s["address"] for s in services}
    assert "http://localhost:8101/health" in service_addrs
    credentialed = [s for s in services if s["requires"]]
    assert credentialed, "expected at least one credentialed deployment service"
    assert "http://localhost:8140/health" in {s["address"] for s in credentialed}
    assert all(SERVICE_ACCESS_DETAIL_REF in s["detailRefs"] for s in credentialed)

    data_addrs = {d["address"] for d in by_kind.get("data-source", [])}
    assert {
        "urn:tellmesh:resource:users-view",
        "urn:tellmesh:resource:invoices-view",
    } <= data_addrs

    conf = _load_account_runtime_conformance()
    if conf is not None:
        contracts = conf.ResourceAccessContracts()
        conf.validate_resource_access(contracts, catalog)


def test_tellmesh_hub_catalog_syncs_to_urtlog_registry(
    repo_root: Path, tmp_path: Path, monkeypatch
) -> None:
    catalog = export_tellmesh_resource_access_catalog(repo_root)
    upserted: list[dict] = []

    class FakeRegistry:
        def upsert(self, entry) -> None:
            upserted.append(entry)

    class FakeUrtClient:
        def __init__(self, _state_dir: Path, *, source: str, repository: str) -> None:
            self.source = source
            self.repository = repository
            self.registry = FakeRegistry()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setitem(
        sys.modules,
        "urtlog",
        SimpleNamespace(UrtClient=FakeUrtClient, RegistryEntry=lambda **kw: kw),
    )

    result = sync_tellmesh_catalog_to_urtlog(catalog, state_dir=tmp_path / "urt_state")
    assert result == {"synced": True, "count": len(catalog["resources"])}
    assert any(
        e["kind"] == "urn"
        and e["sensitivity"] == "secret"
        and e["address"] == "urn:tellmesh:cred:openrouter-api-key"
        for e in upserted
    )
    assert any(
        e["kind"] == "url" and e["address"] == "http://localhost:8140/health"
        for e in upserted
    )
