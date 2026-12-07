from __future__ import annotations

from .cache import get_cached, make_cache_key, set_cached
from .llm_client import LLMClient
from .models import HospitalBill, PolicyTerms

BILL_SYSTEM_PROMPT = """You are a medical billing data extractor for Indian hospital bills.
Extract every line item accurately into the required JSON schema.
Rules:
- Preserve exact line item IDs if present (e.g. L1, L2); otherwise assign L1, L2, ...
- Use YYYY-MM-DD for all dates.
- Map category strictly to one of: room_rent, nursing, doctor_fee, surgery, diagnostics, pharmacy, consumables, admin, implants, package, other.
- Do not invent or omit line items."""

POLICY_SYSTEM_PROMPT = """You are an Indian health insurance policy terms extractor.
Extract sum_insured, room_rent_cap_per_day, copay_pct, sub_limits, exclusions, non_payable_items, and clause_ids into the required JSON schema.
Rules:
- Convert all currency amounts to plain numbers in INR.
- Keep non_payable_items lowercase (e.g. "gloves", "mask", "registration").
- Preserve exact clause identifiers in clause_ids."""


def extract_bill(
    bill_text: str,
    llm: LLMClient,
    claim_id: str | None = None,
    use_cache: bool = True,
) -> tuple[HospitalBill, bool]:
    key = make_cache_key(claim_id, bill_text)
    if use_cache:
        cached = get_cached(key, "extract_bill")
        if cached is not None:
            return HospitalBill.model_validate(cached), True

    bill = llm.generate_structured(
        prompt=f"Extract the itemized hospital bill below:\n\n{bill_text}",
        schema_model=HospitalBill,
        system_prompt=BILL_SYSTEM_PROMPT,
    )
    set_cached(key, "extract_bill", bill.model_dump())
    return bill, False


def extract_policy(
    policy_text: str,
    llm: LLMClient,
    claim_id: str | None = None,
    use_cache: bool = True,
) -> tuple[PolicyTerms, bool]:
    key = make_cache_key(claim_id, policy_text)
    if use_cache:
        cached = get_cached(key, "extract_policy")
        if cached is not None:
            return PolicyTerms.model_validate(cached), True

    policy = llm.generate_structured(
        prompt=f"Extract the health insurance policy terms below:\n\n{policy_text}",
        schema_model=PolicyTerms,
        system_prompt=POLICY_SYSTEM_PROMPT,
    )
    set_cached(key, "extract_policy", policy.model_dump())
    return policy, False
