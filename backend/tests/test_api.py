from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app  # noqa: E402


async def _req(method: str, url: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, url, **kwargs)


def test_health() -> None:
    r = asyncio.run(_req("GET", "/api/health"))
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_and_get_samples() -> None:
    r = asyncio.run(_req("GET", "/api/samples"))
    assert r.status_code == 200
    samples = r.json()
    assert len(samples) == 10

    first_id = samples[0]["claim_id"]
    r2 = asyncio.run(_req("GET", f"/api/samples/{first_id}"))
    assert r2.status_code == 200
    data = r2.json()
    assert "bill_text" in data and "policy_text" in data and "ground_truth" in data


def test_extract_audit_letter_cached_flow() -> None:
    cid = "claim_02_room_rent_prop_deduction"
    sample = asyncio.run(_req("GET", f"/api/samples/{cid}")).json()

    ext = asyncio.run(
        _req(
            "POST",
            "/api/extract",
            json={
                "bill_text": sample["bill_text"],
                "policy_text": sample["policy_text"],
                "claim_id": cid,
                "use_cache": True,
            },
        )
    )
    assert ext.status_code == 200
    ext_data = ext.json()
    assert ext_data["bill_cached"] is True
    assert ext_data["policy_cached"] is True

    aud = asyncio.run(
        _req(
            "POST",
            "/api/audit",
            json={
                "bill": ext_data["bill"],
                "policy": ext_data["policy"],
                "include_advisory": False,
                "claim_id": cid,
                "use_cache": True,
            },
        )
    )
    assert aud.status_code == 200
    audit_data = aud.json()
    assert audit_data["recoverable_amount"] == 4800.0
    assert len(audit_data["findings"]) == 2

    ltr = asyncio.run(
        _req(
            "POST",
            "/api/letter",
            json={
                "bill": ext_data["bill"],
                "policy": ext_data["policy"],
                "audit": audit_data,
                "claim_id": cid,
                "use_cache": True,
            },
        )
    )
    assert ltr.status_code == 200
    assert len(ltr.json()["letter"]) > 100


def test_benchmark_cached() -> None:
    r = asyncio.run(_req("POST", "/api/benchmark", json={"use_cache": True}))
    assert r.status_code == 200
    rep = r.json()
    assert rep["total_claims"] == 10
    assert rep["avg_precision"] == 1.0
    assert rep["avg_recall"] == 1.0
