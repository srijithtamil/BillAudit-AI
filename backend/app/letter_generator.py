from __future__ import annotations

import json
from pydantic import BaseModel, Field

from .cache import get_cached, make_cache_key, set_cached
from .llm_client import LLMClient
from .models import AuditResult, Finding, HospitalBill, PolicyTerms

LETTER_SYSTEM_PROMPT = """You are a senior Indian medical billing & TPA claims advocate.
Draft a formal, professional dispute and appeal letter addressed to the Hospital Billing Superintendent and TPA Claims Desk.
STRICT GROUNDING RULES:
1. Use ONLY the facts, line item IDs, rupee amounts, and policy clauses provided in the JSON input.
2. Do NOT invent any new policy clauses, line items, dates, or rupee amounts.
3. Structure the letter with: Subject, Patient & Admission Summary, Itemized Discrepancies & Policy Citations, Financial Reconciliation (Total Billed, Valid Payable, Patient Liability, Recoverable Overcharges), and Requested Action (revised bill / claim reconsideration within 7 working days)."""

ADVISORY_SYSTEM_PROMPT = """You are a medical billing reviewer.
Review the hospital bill and policy for any suspicious or ambiguous items NOT already covered by deterministic findings.
Return at most 2 advisory items. Set advisory=true, severity="advisory", and rupee_impact=0.0 (advisory items are never counted in totals)."""


class AdvisoryList(BaseModel):
    items: list[Finding] = Field(default_factory=list)


def _fallback_template_letter(
    bill: HospitalBill, policy: PolicyTerms, audit: AuditResult
) -> str:
    lines = [
        f"Subject: Formal Billing Audit & Claim Reconciliation Dispute - {bill.patient} ({bill.hospital_name})",
        "",
        "To,",
        f"The Billing Superintendent, {bill.hospital_name}",
        f"CC: Claims & Grievance Desk, {policy.insurer} ({policy.policy_name})",
        "",
        f"Dear Sir/Madam,",
        "",
        f"We are writing regarding the hospitalization of {bill.patient} from {bill.admission_date} to {bill.discharge_date} ({bill.total_days} days, {bill.room_type}).",
        "",
        "Financial Summary:",
        f"- Total Billed: INR {audit.total_billed:,.2f}",
        f"- Valid Insurer Payable: INR {audit.valid_payable:,.2f}",
        f"- Patient Liability (Policy Deductions): INR {audit.patient_liability:,.2f}",
        f"- Recoverable Hospital Overcharges: INR {audit.recoverable_amount:,.2f}",
        "",
        "Specific Audit Findings:",
    ]
    if not audit.findings:
        lines.append("- No billing discrepancies or policy breaches detected. Claim is valid for full settlement.")
    else:
        for idx, f in enumerate(audit.findings, 1):
            lids = ", ".join(f.line_ids) if f.line_ids else "Claim-level"
            lines.append(
                f"{idx}. [{f.severity.upper()}] {f.rule} (Lines: {lids}) | "
                f"Impact: INR {f.rupee_impact:,.2f} | Citation: {f.policy_clause}\n"
                f"   Details: {f.explanation}"
            )
    lines.extend([
        "",
        f"Requested Action: Kindly issue a revised itemized bill rectifying INR {audit.recoverable_amount:,.2f} in hospital overcharges and process the admissible claim of INR {audit.valid_payable:,.2f} within 7 working days.",
        "",
        "Sincerely,",
        f"Authorized Representative for {bill.patient}",
    ])
    return "\n".join(lines)


def generate_dispute_letter(
    bill: HospitalBill,
    policy: PolicyTerms,
    audit: AuditResult,
    llm: LLMClient,
    claim_id: str | None = None,
    use_cache: bool = True,
) -> tuple[str, bool]:
    payload = {
        "patient": bill.patient,
        "hospital": bill.hospital_name,
        "admission_date": bill.admission_date,
        "discharge_date": bill.discharge_date,
        "room_type": bill.room_type,
        "total_days": bill.total_days,
        "insurer": policy.insurer,
        "policy_name": policy.policy_name,
        "sum_insured": policy.sum_insured,
        "audit_summary": {
            "total_billed": audit.total_billed,
            "valid_payable": audit.valid_payable,
            "patient_liability": audit.patient_liability,
            "recoverable_amount": audit.recoverable_amount,
        },
        "findings": [f.model_dump() for f in audit.findings],
    }
    raw_json = json.dumps(payload, sort_keys=True)
    key = make_cache_key(claim_id, raw_json)

    if use_cache:
        cached = get_cached(key, "letter")
        if cached and "letter" in cached:
            return cached["letter"], True

    if not use_cache:
        letter = llm.generate_text(
            prompt=f"Generate the formal dispute letter from this verified audit JSON:\n\n{raw_json}",
            system_prompt=LETTER_SYSTEM_PROMPT,
        )
    else:
        # In cached mode on cache miss, use grounded deterministic template for instant offline reliability
        letter = _fallback_template_letter(bill, policy, audit)

    set_cached(key, "letter", {"letter": letter})
    return letter, False


def generate_advisory_findings(
    bill: HospitalBill,
    policy: PolicyTerms,
    audit: AuditResult,
    llm: LLMClient,
    claim_id: str | None = None,
    use_cache: bool = True,
) -> list[Finding]:
    raw_json = json.dumps(
        {
            "bill": bill.model_dump(),
            "policy": policy.model_dump(),
            "existing_rules": [f.rule for f in audit.findings],
        },
        sort_keys=True,
    )
    key = make_cache_key(claim_id, raw_json)
    if use_cache:
        cached = get_cached(key, "advisory")
        if cached is not None:
            return [Finding.model_validate(x) for x in cached]

    res = llm.generate_structured(
        prompt=f"Identify any suspicious but unverified billing items:\n\n{raw_json}",
        schema_model=AdvisoryList,
        system_prompt=ADVISORY_SYSTEM_PROMPT,
    )
    cleaned: list[Finding] = []
    for item in res.items[:2]:
        item.advisory = True
        item.severity = "advisory"
        item.rupee_impact = 0.0
        cleaned.append(item)
    set_cached(key, "advisory", [c.model_dump() for c in cleaned])
    return cleaned
