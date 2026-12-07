"""Generate 10 realistic synthetic Indian hospital claims in /samples."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.audit_engine import run_deterministic_audit  # noqa: E402
from app.models import HospitalBill, LineItem, PolicyTerms  # noqa: E402

SAMPLES_DIR = ROOT / "samples"


def format_bill_txt(bill: HospitalBill) -> str:
    lines = [
        f"HOSPITAL ITEMIZED BILL - {bill.hospital_name.upper()}",
        f"Patient Name: {bill.patient}",
        f"Admission Date: {bill.admission_date} | Discharge Date: {bill.discharge_date} ({bill.total_days} Days)",
        f"Room Category: {bill.room_type}",
        "-" * 78,
        f"{'ID':<4} {'Date':<11} {'Description':<34} {'Cat':<12} {'Qty':>3} {'Rate':>8} {'Amount':>9}",
        "-" * 78,
    ]
    for it in bill.line_items:
        lines.append(
            f"{it.id:<4} {it.date:<11} {it.description[:33]:<34} {it.category:<12} "
            f"{it.qty:>3.0f} {it.unit_price:>8,.0f} {it.amount:>9,.0f}"
        )
    lines.extend([
        "-" * 78,
        f"{'DECLARED TOTAL (INR):':<66} {bill.declared_total:>11,.2f}",
    ])
    return "\n".join(lines) + "\n"


def format_policy_txt(policy: PolicyTerms) -> str:
    lines = [
        f"HEALTH INSURANCE POLICY SCHEDULE - {policy.insurer.upper()}",
        f"Policy Plan: {policy.policy_name}",
        f"Sum Insured: INR {policy.sum_insured:,.2f}",
        f"Room Rent Cap: INR {policy.room_rent_cap_per_day:,.2f} per day (Proportionate deduction applies on excess)",
        f"Mandatory Co-Pay: {policy.copay_pct:.0f}%",
        "Sub-Limits: " + (", ".join(f"{k}: INR {v:,.0f}" for k, v in policy.sub_limits.items()) or "None"),
        "Exclusions: " + (", ".join(policy.exclusions) or "Standard IRDAI exclusions"),
        "Non-Payable Items: " + (", ".join(policy.non_payable_items) or "None"),
        "Policy Clauses:",
    ]
    for k, v in policy.clause_ids.items():
        lines.append(f"  - {k}: {v}")
    return "\n".join(lines) + "\n"


STANDARD_CLAUSES = {
    "room_rent_cap": "Clause 2.1 - Room Rent Cap & Proportionate Deduction",
    "sub_limits": "Clause 2.3 - Category Sub-Limits",
    "copay": "Clause 2.4 - Mandatory Co-Payment",
    "non_payable_items": "Clause 3.2 - IRDAI Non-Payable Consumables & Admin",
    "duplicate_charge": "Clause 4.1 - Duplicate & Unsubstantiated Billing",
    "unbundling": "Clause 4.3 - Bundled Room & Package Charges",
    "upcoding": "Clause 4.5 - Reasonable & Customary Charges",
}

STANDARD_NON_PAYABLES = [
    "gloves",
    "mask",
    "registration",
    "admission kit",
    "thermometer",
    "sanitizer",
    "file charges",
]


def make_claims() -> list[tuple[str, str, bool, HospitalBill, PolicyTerms, str]]:
    claims = []

    # 1. Clean Appendectomy
    b1_items = [
        LineItem(id="L1", description="Twin Sharing Room Rent", category="room_rent", qty=3, unit_price=4000, amount=12000, date="2026-01-10"),
        LineItem(id="L2", description="Laparoscopic Appendectomy", category="surgery", qty=1, unit_price=38000, amount=38000, date="2026-01-10"),
        LineItem(id="L3", description="Surgeon Consultation", category="doctor_fee", qty=2, unit_price=1500, amount=3000, date="2026-01-11"),
        LineItem(id="L4", description="CBC Blood Test", category="diagnostics", qty=1, unit_price=500, amount=500, date="2026-01-10"),
        LineItem(id="L5", description="IV Antibiotics & Fluids", category="pharmacy", qty=1, unit_price=4500, amount=4500, date="2026-01-11"),
    ]
    claims.append((
        "claim_01_clean_appendectomy",
        "Clean Laparoscopic Appendectomy",
        True,
        HospitalBill(
            patient="Aarav Sharma", hospital_name="Apollo Spectra Pune",
            admission_date="2026-01-10", discharge_date="2026-01-13",
            room_type="Twin Sharing", total_days=3, line_items=b1_items,
            declared_total=sum(i.amount for i in b1_items),
        ),
        PolicyTerms(
            policy_name="Optima Restore Gold", insurer="HDFC ERGO",
            sum_insured=500000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["Cosmetic surgery"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Clean claim within room rent cap, no duplicates, no unbundling, no non-payables.",
    ))

    # 2. Room Rent Cap Breach + Proportionate Deduction + Unbundling
    b2_items = [
        LineItem(id="L1", description="Deluxe Single Room Rent", category="room_rent", qty=4, unit_price=8000, amount=32000, date="2026-02-01"),
        LineItem(id="L2", description="Nursing Charges", category="nursing", qty=4, unit_price=1200, amount=4800, date="2026-02-01"),
        LineItem(id="L3", description="Surgeon Fee - Cholecystectomy", category="surgery", qty=1, unit_price=40000, amount=40000, date="2026-02-02"),
        LineItem(id="L4", description="Specialist Consultation", category="doctor_fee", qty=4, unit_price=1500, amount=6000, date="2026-02-02"),
        LineItem(id="L5", description="USG Abdomen", category="diagnostics", qty=1, unit_price=1800, amount=1800, date="2026-02-01"),
        LineItem(id="L6", description="Post-Op Pharmacy", category="pharmacy", qty=1, unit_price=6400, amount=6400, date="2026-02-03"),
    ]
    claims.append((
        "claim_02_room_rent_prop_deduction",
        "Deluxe Room Breach + Proportionate Deduction + Unbundled Nursing",
        False,
        HospitalBill(
            patient="Priya Nair", hospital_name="Manipal Hospital Bengaluru",
            admission_date="2026-02-01", discharge_date="2026-02-05",
            room_type="Deluxe Single", total_days=4, line_items=b2_items,
            declared_total=sum(i.amount for i in b2_items),
        ),
        PolicyTerms(
            policy_name="Family Health Optima", insurer="Star Health",
            sum_insured=500000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["Experimental therapy"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Room rent ₹8,000/day vs ₹5,000 cap triggers 37.5% proportionate deduction on associate charges + unbundled nursing.",
    ))

    # 3. Duplicate Charge + Non-Payable Consumables
    b3_items = [
        LineItem(id="L1", description="Semi-Private Room Rent", category="room_rent", qty=3, unit_price=4500, amount=13500, date="2026-02-10"),
        LineItem(id="L2", description="MRI Brain", category="diagnostics", qty=1, unit_price=7500, amount=7500, date="2026-02-10"),
        LineItem(id="L3", description="MRI Brain", category="diagnostics", qty=1, unit_price=7500, amount=7500, date="2026-02-10"),
        LineItem(id="L4", description="Surgical Gloves & Mask Kit", category="consumables", qty=1, unit_price=1800, amount=1800, date="2026-02-10"),
        LineItem(id="L5", description="Hospital Registration & File Charges", category="admin", qty=1, unit_price=1200, amount=1200, date="2026-02-10"),
        LineItem(id="L6", description="Neurologist Consultation", category="doctor_fee", qty=3, unit_price=1500, amount=4500, date="2026-02-11"),
    ]
    claims.append((
        "claim_03_duplicate_and_consumables",
        "Duplicate MRI + Non-Payable Consumables & Admin",
        False,
        HospitalBill(
            patient="Rohan Deshmukh", hospital_name="Ruby Hall Clinic Pune",
            admission_date="2026-02-10", discharge_date="2026-02-13",
            room_type="Semi-Private", total_days=3, line_items=b3_items,
            declared_total=sum(i.amount for i in b3_items),
        ),
        PolicyTerms(
            policy_name="Care Advantage", insurer="Care Health",
            sum_insured=500000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["Dental"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Duplicate MRI Brain on same date + non-payable gloves/mask and registration/file charges.",
    ))

    # 4. Cardiac Stent Upcoding + Duplicate ECG + 10% Co-pay
    b4_items = [
        LineItem(id="L1", description="ICU Room Rent", category="room_rent", qty=3, unit_price=8000, amount=24000, date="2026-03-01"),
        LineItem(id="L2", description="Drug Eluting Stent (DES)", category="implants", qty=1, unit_price=95000, amount=95000, date="2026-03-01"),
        LineItem(id="L3", description="ECG", category="diagnostics", qty=1, unit_price=450, amount=450, date="2026-03-01"),
        LineItem(id="L4", description="ECG", category="diagnostics", qty=1, unit_price=450, amount=450, date="2026-03-01"),
        LineItem(id="L5", description="2D Echo", category="diagnostics", qty=1, unit_price=2800, amount=2800, date="2026-03-02"),
        LineItem(id="L6", description="Cardiac Pharmacy", category="pharmacy", qty=1, unit_price=9500, amount=9500, date="2026-03-02"),
    ]
    claims.append((
        "claim_04_cardiac_stent_upcoding",
        "Coronary Stent Price Outlier + Duplicate ECG + 10% Co-pay",
        False,
        HospitalBill(
            patient="Suresh Iyer", hospital_name="Fortis Hospital Mumbai",
            admission_date="2026-03-01", discharge_date="2026-03-04",
            room_type="ICU", total_days=3, line_items=b4_items,
            declared_total=sum(i.amount for i in b4_items),
        ),
        PolicyTerms(
            policy_name="Silver Health", insurer="Bajaj Allianz",
            sum_insured=1000000, room_rent_cap_per_day=10000, copay_pct=10,
            sub_limits={}, exclusions=["Preventive checkups"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "DES Stent billed at ₹95,000 vs ₹40,000 reference max + duplicate ECG + 10% co-pay.",
    ))

    # 5. Cataract Sub-limit + Non-payable Admission Kit + Unbundled RMO Visit
    b5_items = [
        LineItem(id="L1", description="Daycare Room Rent", category="room_rent", qty=1, unit_price=3000, amount=3000, date="2026-03-10"),
        LineItem(id="L2", description="Cataract Surgery Phaco with IOL", category="surgery", qty=1, unit_price=42000, amount=42000, date="2026-03-10"),
        LineItem(id="L3", description="RMO Visit Charges", category="doctor_fee", qty=1, unit_price=1500, amount=1500, date="2026-03-10"),
        LineItem(id="L4", description="Admission Kit & Thermometer", category="consumables", qty=1, unit_price=950, amount=950, date="2026-03-10"),
    ]
    claims.append((
        "claim_05_cataract_sublimit",
        "Cataract Sub-limit Breach + Unbundled RMO + Non-Payable Kit",
        False,
        HospitalBill(
            patient="Meena Kulkarni", hospital_name="Sankara Eye Hospital",
            admission_date="2026-03-10", discharge_date="2026-03-10",
            room_type="Daycare", total_days=1, line_items=b5_items,
            declared_total=sum(i.amount for i in b5_items),
        ),
        PolicyTerms(
            policy_name="Arogya Sanjeevani", insurer="New India Assurance",
            sum_insured=300000, room_rent_cap_per_day=5000, copay_pct=5,
            sub_limits={"surgery": 30000}, exclusions=["Spectacles"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Cataract surgery ₹42,000 exceeds ₹30,000 surgery sub-limit + unbundled RMO + non-payable kit + 5% co-pay.",
    ))

    # 6. Clean Dengue Ward Stay
    b6_items = [
        LineItem(id="L1", description="General Ward Room Rent", category="room_rent", qty=4, unit_price=2500, amount=10000, date="2026-04-01"),
        LineItem(id="L2", description="CBC Blood Test", category="diagnostics", qty=4, unit_price=450, amount=1800, date="2026-04-01"),
        LineItem(id="L3", description="Physician Consultation", category="doctor_fee", qty=4, unit_price=1000, amount=4000, date="2026-04-02"),
        LineItem(id="L4", description="IV Fluids & Antipyretics", category="pharmacy", qty=1, unit_price=3200, amount=3200, date="2026-04-02"),
    ]
    claims.append((
        "claim_06_clean_dengue_ward",
        "Clean Dengue Fever Ward Admission",
        True,
        HospitalBill(
            patient="Vikram Joshi", hospital_name="KEM Hospital Pune",
            admission_date="2026-04-01", discharge_date="2026-04-05",
            room_type="General Ward", total_days=4, line_items=b6_items,
            declared_total=sum(i.amount for i in b6_items),
        ),
        PolicyTerms(
            policy_name="MyHealth Suraksha", insurer="HDFC ERGO",
            sum_insured=500000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["OPD"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Clean dengue fever admission within room rent cap and reference tariffs.",
    ))

    # 7. Ortho TKR Multi-Error
    b7_items = [
        LineItem(id="L1", description="Single Private Room Rent", category="room_rent", qty=5, unit_price=7500, amount=37500, date="2026-04-10"),
        LineItem(id="L2", description="Nursing Charges", category="nursing", qty=5, unit_price=1000, amount=5000, date="2026-04-10"),
        LineItem(id="L3", description="Knee Prosthesis Implant", category="implants", qty=1, unit_price=145000, amount=145000, date="2026-04-11"),
        LineItem(id="L4", description="Orthopaedic Surgeon Fee", category="surgery", qty=1, unit_price=45000, amount=45000, date="2026-04-11"),
        LineItem(id="L5", description="Physiotherapy Session", category="other", qty=4, unit_price=900, amount=3600, date="2026-04-12"),
        LineItem(id="L6", description="Sanitizer & Gloves", category="consumables", qty=1, unit_price=2200, amount=2200, date="2026-04-11"),
    ]
    claims.append((
        "claim_07_ortho_tkr_multi_error",
        "Total Knee Replacement Multi-Error",
        False,
        HospitalBill(
            patient="Kamala Devi", hospital_name="Max Super Speciality Delhi",
            admission_date="2026-04-10", discharge_date="2026-04-15",
            room_type="Single Private", total_days=5, line_items=b7_items,
            declared_total=sum(i.amount for i in b7_items),
        ),
        PolicyTerms(
            policy_name="Senior Citizen Red Carpet", insurer="Star Health",
            sum_insured=1000000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["Joint replacement waiting period waived"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Multiple errors: upcoded knee implant, room rent breach + proportionate deduction, unbundled nursing, non-payable consumables.",
    ))

    # 8. Maternity Package Unbundling + Co-pay
    b8_items = [
        LineItem(id="L1", description="Maternity C-Section Package", category="package", qty=1, unit_price=65000, amount=65000, date="2026-05-01"),
        LineItem(id="L2", description="Operation Theatre Charges", category="surgery", qty=1, unit_price=12000, amount=12000, date="2026-05-01"),
        LineItem(id="L3", description="Anaesthesia Charges", category="doctor_fee", qty=1, unit_price=8000, amount=8000, date="2026-05-01"),
        LineItem(id="L4", description="Patient Diet Charges", category="other", qty=3, unit_price=800, amount=2400, date="2026-05-02"),
        LineItem(id="L5", description="Newborn Pharmacy", category="pharmacy", qty=1, unit_price=4600, amount=4600, date="2026-05-02"),
    ]
    claims.append((
        "claim_08_maternity_unbundling",
        "Maternity Package Unbundling + 20% Co-pay",
        False,
        HospitalBill(
            patient="Ananya Verma", hospital_name="Cloudnine Hospital Bengaluru",
            admission_date="2026-05-01", discharge_date="2026-05-04",
            room_type="Package Suite", total_days=3, line_items=b8_items,
            declared_total=sum(i.amount for i in b8_items),
        ),
        PolicyTerms(
            policy_name="Corporate Group Health", insurer="ICICI Lombard",
            sum_insured=500000, room_rent_cap_per_day=8000, copay_pct=20,
            sub_limits={}, exclusions=["Infertility"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "OT charges, anaesthesia, and diet billed separately alongside all-inclusive maternity package + 20% co-pay.",
    ))

    # 9. ICU Upcoded CT Scan + Duplicate CBC + 15% Co-pay
    b9_items = [
        LineItem(id="L1", description="ICU Bed Charges", category="room_rent", qty=3, unit_price=9000, amount=27000, date="2026-05-15"),
        LineItem(id="L2", description="CT Scan Chest", category="diagnostics", qty=1, unit_price=14000, amount=14000, date="2026-05-15"),
        LineItem(id="L3", description="CBC Blood Test", category="diagnostics", qty=1, unit_price=550, amount=550, date="2026-05-16"),
        LineItem(id="L4", description="CBC Blood Test", category="diagnostics", qty=1, unit_price=550, amount=550, date="2026-05-16"),
        LineItem(id="L5", description="Pulmonologist Consultation", category="doctor_fee", qty=3, unit_price=1800, amount=5400, date="2026-05-16"),
        LineItem(id="L6", description="ICU Pharmacy", category="pharmacy", qty=1, unit_price=11500, amount=11500, date="2026-05-17"),
    ]
    claims.append((
        "claim_09_icu_copay_diagnostics",
        "ICU Upcoded CT Chest + Duplicate CBC + 15% Co-pay",
        False,
        HospitalBill(
            patient="Rajesh Gupta", hospital_name="Medanta Gurugram",
            admission_date="2026-05-15", discharge_date="2026-05-18",
            room_type="ICU", total_days=3, line_items=b9_items,
            declared_total=sum(i.amount for i in b9_items),
        ),
        PolicyTerms(
            policy_name="Niva Bupa ReAssure", insurer="Niva Bupa",
            sum_insured=1000000, room_rent_cap_per_day=10000, copay_pct=15,
            sub_limits={}, exclusions=["Alcoholism"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "CT Scan Chest billed at ₹14,000 vs ₹6,500 reference max + duplicate CBC + 15% co-pay.",
    ))

    # 10. Clean Laparoscopic Cholecystectomy
    b10_items = [
        LineItem(id="L1", description="Semi-Private Room Rent", category="room_rent", qty=2, unit_price=4500, amount=9000, date="2026-06-01"),
        LineItem(id="L2", description="Laparoscopic Cholecystectomy", category="surgery", qty=1, unit_price=42000, amount=42000, date="2026-06-01"),
        LineItem(id="L3", description="X-Ray Chest", category="diagnostics", qty=1, unit_price=700, amount=700, date="2026-06-01"),
        LineItem(id="L4", description="Surgeon Consultation", category="doctor_fee", qty=2, unit_price=1500, amount=3000, date="2026-06-02"),
        LineItem(id="L5", description="Discharge Medicines", category="pharmacy", qty=1, unit_price=2800, amount=2800, date="2026-06-02"),
    ]
    claims.append((
        "claim_10_clean_gallbladder",
        "Clean Laparoscopic Cholecystectomy",
        True,
        HospitalBill(
            patient="Sneha Reddy", hospital_name="KIMS Hospital Hyderabad",
            admission_date="2026-06-01", discharge_date="2026-06-03",
            room_type="Semi-Private", total_days=2, line_items=b10_items,
            declared_total=sum(i.amount for i in b10_items),
        ),
        PolicyTerms(
            policy_name="Optima Secure", insurer="HDFC ERGO",
            sum_insured=500000, room_rent_cap_per_day=5000, copay_pct=0,
            sub_limits={}, exclusions=["Cosmetic"],
            non_payable_items=STANDARD_NON_PAYABLES, clause_ids=STANDARD_CLAUSES,
        ),
        "Clean gallbladder surgery claim within room cap and reference prices.",
    ))

    return claims


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for claim_id, title, is_clean, bill, policy, notes in make_claims():
        cdir = SAMPLES_DIR / claim_id
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "bill.txt").write_text(format_bill_txt(bill), encoding="utf-8")
        (cdir / "policy.txt").write_text(format_policy_txt(policy), encoding="utf-8")
        (cdir / "bill.json").write_text(bill.model_dump_json(indent=2), encoding="utf-8")
        (cdir / "policy.json").write_text(policy.model_dump_json(indent=2), encoding="utf-8")

        audit = run_deterministic_audit(bill, policy)
        gt = {
            "claim_id": claim_id,
            "title": title,
            "is_clean": is_clean,
            "expected_findings": [
                {
                    "rule": f.rule,
                    "line_ids": f.line_ids,
                    "rupee_impact": f.rupee_impact,
                }
                for f in audit.findings
            ],
            "expected_total_flagged": round(sum(f.rupee_impact for f in audit.findings), 2),
            "notes": notes,
        }
        (cdir / "ground_truth.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")
        print(
            f"{claim_id}: billed=₹{audit.total_billed:,.0f}, payable=₹{audit.valid_payable:,.0f}, "
            f"recoverable=₹{audit.recoverable_amount:,.0f}, findings={len(audit.findings)}"
        )


if __name__ == "__main__":
    main()

