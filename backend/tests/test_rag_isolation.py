"""R-3: tenant-private chunks never cross tenants; every chunk is version-stamped and attributed."""

from __future__ import annotations

from sqlalchemy import select

from app.models import Chunk, GroundingSource
from app.services.rag import retrieve

PRIVATE_QUERY = "Contoso escalation path intune-logs Contoso-Autopilot-Devices enrollment runbook"


def test_cross_tenant_query_returns_zero_private_chunks(session, seeded):
    fabrikam = seeded["tenants"]["fabrikam"]
    contoso = seeded["tenants"]["contoso"]
    for tenant in seeded["tenants"].values():
        if tenant == contoso:
            continue
        results = retrieve(session, PRIVATE_QUERY, tenant_id=tenant, product="Intune", k=50)
        assert all(r.tenant_id is None for r in results)
    own = retrieve(session, PRIVATE_QUERY, tenant_id=contoso, product="Intune", k=50)
    assert any(r.tenant_id == contoso for r in own)
    assert fabrikam != contoso


def test_every_chunk_is_version_stamped(session, seeded):
    rows = session.execute(select(Chunk, GroundingSource).join(GroundingSource)).all()
    assert rows
    for chunk, src in rows:
        assert src.repo_or_name and src.doc_path and chunk.section and src.version_stamp
        if chunk.tenant_id is None:
            assert src.license == "CC-BY-4.0"
            assert src.repo_or_name.startswith("MicrosoftDocs/")


def test_citations_link_to_versioned_chunks(session, seeded):
    res = retrieve(session, "550 5.7.708 outbound connector", tenant_id=seeded["tenants"]["fabrikam"],
                   product="Exchange Online")
    for i, r in enumerate(res, start=1):
        c = r.citation(i)
        assert c["chunk_id"] and c["version"] and c["repo"] and c["path"] and c["license"]
