"""CRM / ICM adapter (Dynamics / DFM is the system of record; we never own SoR state).

``StubCRMAdapter`` is the local and CI implementation. A production adapter implements the same
protocol against the CRM REST API. Only redacted payloads and status transitions cross this boundary.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol


class CRMAdapter(Protocol):
    def create_case(self, tenant_id: str, title: str, severity: str) -> str: ...
    def sync_status(self, crm_ticket_id: str, status: str, note: str = "") -> None: ...
    def open_icm(self, incident_id: str, severity: str, title: str) -> str: ...


@dataclass
class StubCRMAdapter:
    events: list[dict] = field(default_factory=list)
    _seq: itertools.count = field(default_factory=lambda: itertools.count(260_000))

    def create_case(self, tenant_id: str, title: str, severity: str) -> str:
        crm_id = f"CRM-{next(self._seq)}"
        self.events.append({"type": "create", "crm_id": crm_id, "tenant_id": tenant_id, "severity": severity,
                            "at": datetime.now(UTC).isoformat()})
        return crm_id

    def sync_status(self, crm_ticket_id: str, status: str, note: str = "") -> None:
        self.events.append({"type": "status", "crm_id": crm_ticket_id, "status": status, "note": note,
                            "at": datetime.now(UTC).isoformat()})

    def open_icm(self, incident_id: str, severity: str, title: str) -> str:
        icm_id = f"ICM-{next(self._seq)}"
        self.events.append({"type": "icm", "icm_id": icm_id, "incident_id": incident_id, "severity": severity,
                            "at": datetime.now(UTC).isoformat()})
        return icm_id


crm: CRMAdapter = StubCRMAdapter()
