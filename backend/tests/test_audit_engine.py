from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.audit_engine import run_deterministic_audit  # noqa: E402
from app.models import GroundTruth, HospitalBill, LineItem, PolicyTerms  # noqa: E402

SAMPLES_DIR = ROOT / "samples"


def load_claim(claim_id: str) -> tuple[HospitalBill, PolicyTerms, GroundTruth]:
    cdir = SAMPLES_DIR / claim_id
    bill = HospitalBill.model_validate_json((cdir / "bill.json").read_text(encoding="utf-8"))
    policy = PolicyTerms.model_validate_json((cdir / "policy.json").read_text(encoding="utf-8"))
    gt = GroundTruth.model_validate_json((cdir / "ground_truth.json").read_text(encoding="utf-8"))
    return bill, policy, gt


def test_duplicate_charge_rule() -> None:
    bill, policy, _ = load_claim("claim_03_duplicate_and_consumables")
    res = run_deterministic_audit(bill, policy)
    dups = [f for f in res.findings if f.rule == "duplicate_charge"]
    assert len(dups) == 1
    assert dups[0].line_ids == ["L3"]
    assert dups[0].rupee_impact == 7500.0


def test_unbundling_rule() -> None:
    bill, policy, _ = load_claim("claim_08_maternity_unbundling")
    res = run_deterministic_audit(bill, policy)
    unbundled = [f for f in res.findings if f.rule == "unbundling"]
    assert len(unbundled) == 1
    assert set(unbundled[0].line_ids) == {"L2", "L3", "L4"}
    assert unbundled[0].rupee_impact == 22400.0


def test_non_payable_consumables_rule() -> None:
    bill, policy, _ = load_claim("claim_03_duplicate_and_consumables")
    res = run_deterministic_audit(bill, policy)
    nps = [f for f in res.findings if f.rule == "non_payable_consumable"]
    assert len(nps) == 1
    assert set(nps[0].line_ids) == {"L4", "L5"}
    assert nps[0].rupee_impact == 3000.0


def test_room_rent_proportionate_deduction_rule() -> None:
    bill, policy, _ = load_claim("claim_02_room_rent_prop_deduction")
    res = run_deterministic_audit(bill, policy)
    prop = [f for f in res.findings if f.rule == "room_rent_proportionate_deduction"]
    assert len(prop) == 1
    # Room excess: (8000-5000)*4 = 12000
    # Prop ratio: 3000/8000 = 0.375 on (40000 + 6000 + 1800) = 47800 * 0.375 = 17925
    # Total = 29925
    assert prop[0].rupee_impact == 29925.0


def test_sub_limit_and_copay_rules() -> None:
    bill, policy, _ = load_claim("claim_05_cataract_sublimit")
    res = run_deterministic_audit(bill, policy)
    sub = [f for f in res.findings if f.rule == "sub_limit_breach"]
    cop = [f for f in res.findings if f.rule == "copay"]
    assert len(sub) == 1
    assert sub[0].rupee_impact == 12000.0
    assert len(cop) == 1
    assert cop[0].rupee_impact == 1650.0


def test_upcoding_price_outlier_rule() -> None:
    bill, policy, _ = load_claim("claim_04_cardiac_stent_upcoding")
    res = run_deterministic_audit(bill, policy)
    up = [f for f in res.findings if f.rule == "upcoding_price_outlier"]
    assert len(up) == 1
    assert up[0].line_ids == ["L2"]
    assert up[0].rupee_impact == 55000.0


def test_clean_claims_have_zero_findings() -> None:
    for cid in [
        "claim_01_clean_appendectomy",
        "claim_06_clean_dengue_ward",
        "claim_10_clean_gallbladder",
    ]:
        bill, policy, gt = load_claim(cid)
        assert gt.is_clean is True
        res = run_deterministic_audit(bill, policy)
        assert res.findings == []
        assert res.recoverable_amount == 0.0
        assert res.valid_payable == res.total_billed


@pytest.mark.parametrize(
    "claim_dir",
    sorted([p for p in (ROOT / "samples").iterdir() if p.is_dir()]),
    ids=lambda p: p.name,
)
def test_all_sample_claims_match_ground_truth_and_balance(claim_dir: Path) -> None:
    bill, policy, gt = load_claim(claim_dir.name)
    res = run_deterministic_audit(bill, policy)

    # Financial conservation invariant
    assert round(res.valid_payable + res.patient_liability + res.recoverable_amount, 2) == round(
        res.total_billed, 2
    )

    # Rules & amounts match ground truth
    actual_rules = sorted(f.rule for f in res.findings)
    expected_rules = sorted(ef.rule for ef in gt.expected_findings)
    assert actual_rules == expected_rules
    assert round(sum(f.rupee_impact for f in res.findings), 2) == gt.expected_total_flagged

