from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from .models import AuditResult, Finding, HospitalBill, LineItem, PolicyTerms

DEFAULT_REF_PATH = Path(__file__).resolve().parents[2] / "samples" / "reference_prices.json"

UNBUNDLED_ROOM_KEYWORDS = (
    "nursing",
    "rmo visit",
    "dmo visit",
    "resident doctor",
    "housekeeping",
    "diet charges",
    "patient diet",
    "linen charges",
    "biomedical waste",
    "bedside attendant",
)

UNBUNDLED_PACKAGE_KEYWORDS = (
    "ot charges",
    "operation theatre",
    "anaesthesia",
    "anesthesia",
    "ot consumables",
)

HOSPITAL_ERROR_RULES = {
    "duplicate_charge",
    "unbundling",
    "non_payable_consumable",
    "upcoding_price_outlier",
}


def load_reference_prices(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or DEFAULT_REF_PATH
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return data.get("items", [])


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()


def run_deterministic_audit(
    bill: HospitalBill,
    policy: PolicyTerms,
    ref_prices: list[dict[str, Any]] | None = None,
) -> AuditResult:
    """Run all deterministic audit rules on a structured bill and policy.

    No LLM math is performed here. Each rule produces structured Finding objects
    with exact line_ids, rupee_impact, and policy_clause citations.
    """
    if ref_prices is None:
        ref_prices = load_reference_prices()

    findings: list[Finding] = []
    flagged_hospital_error_ids: set[str] = set()
    item_by_id: dict[str, LineItem] = {item.id: item for item in bill.line_items}

    # ------------------------------------------------------------------
    # Rule 1: Duplicate charges (same normalized description + date + amount)
    # ------------------------------------------------------------------
    dup_groups: dict[tuple[str, str, float], list[LineItem]] = defaultdict(list)
    for item in bill.line_items:
        key = (_norm(item.description), item.date.strip(), round(item.amount, 2))
        dup_groups[key].append(item)

    for (desc_norm, dt, amt), group in dup_groups.items():
        if len(group) > 1 and amt > 0:
            dup_items = group[1:]
            dup_ids = [i.id for i in dup_items]
            impact = round(sum(i.amount for i in dup_items), 2)
            flagged_hospital_error_ids.update(dup_ids)
            findings.append(
                Finding(
                    rule="duplicate_charge",
                    severity="high",
                    line_ids=dup_ids,
                    rupee_impact=impact,
                    policy_clause=policy.clause_ids.get(
                        "duplicate_charge", "Clause 4.1 - Duplicate & Unsubstantiated Billing"
                    ),
                    explanation=(
                        f"Duplicate billing detected for '{group[0].description}' on {dt} "
                        f"(₹{amt:,.2f} billed {len(group)} times; original line {group[0].id}, "
                        f"duplicate line(s) {', '.join(dup_ids)})."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Rule 2: Unbundling (items already included in room rent or package)
    # ------------------------------------------------------------------
    has_room_rent = any(i.category == "room_rent" for i in bill.line_items)
    has_package = any(i.category == "package" for i in bill.line_items)

    if has_room_rent or has_package:
        unbundled_items: list[LineItem] = []
        for item in bill.line_items:
            if item.id in flagged_hospital_error_ids:
                continue
            desc_l = item.description.lower()
            is_room_bundled = (
                item.category == "nursing"
                or any(kw in desc_l for kw in UNBUNDLED_ROOM_KEYWORDS)
            )
            is_pkg_bundled = has_package and (
                any(kw in desc_l for kw in UNBUNDLED_PACKAGE_KEYWORDS)
            )
            if is_room_bundled or is_pkg_bundled:
                unbundled_items.append(item)

        if unbundled_items:
            ids = [i.id for i in unbundled_items]
            impact = round(sum(i.amount for i in unbundled_items), 2)
            flagged_hospital_error_ids.update(ids)
            descs = ", ".join(f"{i.description} ({i.id})" for i in unbundled_items)
            findings.append(
                Finding(
                    rule="unbundling",
                    severity="high",
                    line_ids=ids,
                    rupee_impact=impact,
                    policy_clause=policy.clause_ids.get(
                        "unbundling", "Clause 4.3 - Bundled Room & Package Charges"
                    ),
                    explanation=(
                        f"Charges billed separately despite being bundled in room rent/package: {descs}."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Rule 3: Non-payable consumables & admin items
    # ------------------------------------------------------------------
    non_payable_terms = [_norm(t) for t in policy.non_payable_items if t.strip()]
    if non_payable_terms:
        np_items: list[LineItem] = []
        for item in bill.line_items:
            if item.id in flagged_hospital_error_ids:
                continue
            desc_n = _norm(item.description)
            if any(term in desc_n for term in non_payable_terms):
                np_items.append(item)

        if np_items:
            ids = [i.id for i in np_items]
            impact = round(sum(i.amount for i in np_items), 2)
            flagged_hospital_error_ids.update(ids)
            descs = ", ".join(f"{i.description} ({i.id})" for i in np_items)
            findings.append(
                Finding(
                    rule="non_payable_consumable",
                    severity="medium",
                    line_ids=ids,
                    rupee_impact=impact,
                    policy_clause=policy.clause_ids.get(
                        "non_payable_items",
                        "Clause 3.2 - IRDAI Non-Payable Consumables & Admin",
                    ),
                    explanation=(
                        f"Non-payable consumables/administrative items per policy schedule: {descs}."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Rule 4: Upcoding / price outliers against reference price table
    # ------------------------------------------------------------------
    for item in bill.line_items:
        if item.id in flagged_hospital_error_ids:
            continue
        desc_n = _norm(item.description)
        matched_ref = None
        for ref in ref_prices:
            if any(_norm(alias) in desc_n for alias in ref.get("aliases", [])):
                matched_ref = ref
                break
        if matched_ref:
            max_reasonable = float(matched_ref["max_reasonable"])
            if item.unit_price > max_reasonable * 1.25:
                excess = round((item.unit_price - max_reasonable) * item.qty, 2)
                ratio = item.unit_price / max_reasonable
                flagged_hospital_error_ids.add(item.id)
                findings.append(
                    Finding(
                        rule="upcoding_price_outlier",
                        severity="high" if ratio >= 1.75 else "medium",
                        line_ids=[item.id],
                        rupee_impact=excess,
                        policy_clause=policy.clause_ids.get(
                            "upcoding", "Clause 4.5 - Reasonable & Customary Charges"
                        ),
                        explanation=(
                            f"'{item.description}' billed at ₹{item.unit_price:,.2f}/unit "
                            f"({ratio:.1f}x reference max ₹{max_reasonable:,.2f}); "
                            f"excess overcharge of ₹{excess:,.2f}."
                        ),
                    )
                )

    # ------------------------------------------------------------------
    # Rule 5: Room-rent cap breach + Proportionate Deduction
    # ------------------------------------------------------------------
    room_items = [
        i for i in bill.line_items
        if i.category == "room_rent" and i.id not in flagged_hospital_error_ids
    ]
    room_prop_deduction = 0.0
    prop_ratio = 0.0
    if room_items and policy.room_rent_cap_per_day > 0:
        total_room_rent = sum(i.amount for i in room_items)
        room_days = sum(i.qty for i in room_items) or float(bill.total_days)
        actual_rate = total_room_rent / room_days
        if actual_rate > policy.room_rent_cap_per_day:
            room_excess = (actual_rate - policy.room_rent_cap_per_day) * room_days
            prop_ratio = (actual_rate - policy.room_rent_cap_per_day) / actual_rate

            # Associate medical charges subject to proportionate deduction
            # (doctor fees, surgery, diagnostics, other; excludes pharmacy/implants/package & already flagged)
            assoc_categories = {"doctor_fee", "surgery", "diagnostics", "other"}
            assoc_items = [
                i for i in bill.line_items
                if i.category in assoc_categories and i.id not in flagged_hospital_error_ids
            ]
            assoc_total = sum(i.amount for i in assoc_items)
            prop_cut = assoc_total * prop_ratio
            room_prop_deduction = round(room_excess + prop_cut, 2)

            affected_ids = [i.id for i in room_items] + [i.id for i in assoc_items]
            findings.append(
                Finding(
                    rule="room_rent_proportionate_deduction",
                    severity="high",
                    line_ids=affected_ids,
                    rupee_impact=room_prop_deduction,
                    policy_clause=policy.clause_ids.get(
                        "room_rent_cap",
                        "Clause 2.1 - Room Rent Cap & Proportionate Deduction",
                    ),
                    explanation=(
                        f"Room rent ₹{actual_rate:,.2f}/day exceeds policy cap of "
                        f"₹{policy.room_rent_cap_per_day:,.2f}/day (room excess ₹{room_excess:,.2f}). "
                        f"Proportionate deduction of {prop_ratio * 100:.1f}% applies to ₹{assoc_total:,.2f} "
                        f"in associate charges (₹{prop_cut:,.2f} deduction)."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Rule 6: Sub-limit breaches & Co-pay
    # ------------------------------------------------------------------
    sub_limit_deduction = 0.0
    for cat, limit in policy.sub_limits.items():
        cat_items = [
            i for i in bill.line_items
            if i.category == cat and i.id not in flagged_hospital_error_ids
        ]
        if not cat_items:
            continue
        cat_total = sum(i.amount for i in cat_items)
        # If proportionate deduction already reduced associate categories, apply on net
        if prop_ratio > 0 and cat in {"doctor_fee", "surgery", "diagnostics", "other"}:
            cat_total = cat_total * (1.0 - prop_ratio)
        if cat_total > limit:
            excess = round(cat_total - limit, 2)
            sub_limit_deduction += excess
            findings.append(
                Finding(
                    rule="sub_limit_breach",
                    severity="medium",
                    line_ids=[i.id for i in cat_items],
                    rupee_impact=excess,
                    policy_clause=policy.clause_ids.get(
                        "sub_limits", f"Clause 2.3 - Category Sub-Limit ({cat})"
                    ),
                    explanation=(
                        f"Category '{cat}' net charges of ₹{cat_total:,.2f} exceed "
                        f"policy sub-limit of ₹{limit:,.2f} by ₹{excess:,.2f}."
                    ),
                )
            )

    total_billed = round(sum(i.amount for i in bill.line_items), 2)
    recoverable_amount = round(
        sum(f.rupee_impact for f in findings if f.rule in HOSPITAL_ERROR_RULES), 2
    )
    pre_copay_payable = max(
        0.0, total_billed - recoverable_amount - room_prop_deduction - sub_limit_deduction
    )

    copay_deduction = 0.0
    if policy.copay_pct > 0 and pre_copay_payable > 0:
        copay_deduction = round(pre_copay_payable * (policy.copay_pct / 100.0), 2)
        findings.append(
            Finding(
                rule="copay",
                severity="low",
                line_ids=[],
                rupee_impact=copay_deduction,
                policy_clause=policy.clause_ids.get(
                    "copay", "Clause 2.4 - Mandatory Co-Payment"
                ),
                explanation=(
                    f"Policy requires {policy.copay_pct:.0f}% co-pay on admissible claim "
                    f"amount of ₹{pre_copay_payable:,.2f} (₹{copay_deduction:,.2f})."
                ),
            )
        )

    valid_payable = round(max(0.0, pre_copay_payable - copay_deduction), 2)
    if valid_payable > policy.sum_insured:
        si_excess = round(valid_payable - policy.sum_insured, 2)
        valid_payable = round(policy.sum_insured, 2)
        findings.append(
            Finding(
                rule="sum_insured_cap",
                severity="high",
                line_ids=[],
                rupee_impact=si_excess,
                policy_clause=policy.clause_ids.get(
                    "sum_insured", "Clause 1.1 - Sum Insured Limit"
                ),
                explanation=(
                    f"Admissible claim exceeds Sum Insured of ₹{policy.sum_insured:,.2f} "
                    f"by ₹{si_excess:,.2f}."
                ),
            )
        )

    patient_liability = round(max(0.0, total_billed - valid_payable - recoverable_amount), 2)

    # Sort findings by rupee_impact descending
    findings.sort(key=lambda f: f.rupee_impact, reverse=True)

    return AuditResult(
        total_billed=total_billed,
        valid_payable=valid_payable,
        patient_liability=patient_liability,
        recoverable_amount=recoverable_amount,
        findings=findings,
        advisory_findings=[],
    )

