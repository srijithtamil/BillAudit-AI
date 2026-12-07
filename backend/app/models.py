from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, model_validator


CategoryType = Literal[
    "room_rent",
    "nursing",
    "doctor_fee",
    "surgery",
    "diagnostics",
    "pharmacy",
    "consumables",
    "admin",
    "implants",
    "package",
    "other",
]

SeverityType = Literal["high", "medium", "low", "advisory"]


class LineItem(BaseModel):
    id: str = Field(..., description="Line item identifier e.g. L1, L2")
    description: str
    category: CategoryType = "other"
    qty: float = Field(1.0, gt=0)
    unit_price: float = Field(..., ge=0)
    amount: float = Field(..., ge=0)
    date: str = Field(..., description="Service date in YYYY-MM-DD format")

    @model_validator(mode="after")
    def validate_amount_consistency(self) -> "LineItem":
        # Allow minor rounding differences; if amount is 0 and unit_price > 0, compute it
        if self.amount == 0 and self.unit_price > 0:
            self.amount = round(self.qty * self.unit_price, 2)
        return self


class HospitalBill(BaseModel):
    patient: str
    hospital_name: str = "City Care Hospital"
    admission_date: str
    discharge_date: str
    room_type: str
    total_days: int = Field(..., ge=1)
    line_items: list[LineItem]
    declared_total: float = Field(..., ge=0)


class PolicyTerms(BaseModel):
    policy_name: str = "Standard Health Shield"
    insurer: str = "National Health Insurance Co."
    sum_insured: float = Field(..., gt=0)
    room_rent_cap_per_day: float = Field(..., ge=0)
    copay_pct: float = Field(0.0, ge=0, le=100)
    sub_limits: dict[str, float] = Field(default_factory=dict)
    exclusions: list[str] = Field(default_factory=list)
    non_payable_items: list[str] = Field(default_factory=list)
    clause_ids: dict[str, str] = Field(default_factory=dict)


class Finding(BaseModel):
    rule: str
    severity: SeverityType
    line_ids: list[str]
    rupee_impact: float = Field(..., ge=0)
    policy_clause: str
    explanation: str
    advisory: bool = False


class AuditResult(BaseModel):
    total_billed: float
    valid_payable: float
    patient_liability: float
    recoverable_amount: float
    findings: list[Finding]
    advisory_findings: list[Finding] = Field(default_factory=list)


class ExpectedFinding(BaseModel):
    rule: str
    line_ids: list[str]
    rupee_impact: float


class GroundTruth(BaseModel):
    claim_id: str
    title: str
    is_clean: bool = False
    expected_findings: list[ExpectedFinding]
    expected_total_flagged: float
    notes: str = ""


class BenchmarkClaimResult(BaseModel):
    claim_id: str
    title: str
    is_clean: bool
    precision: float
    recall: float
    f1: float
    predicted_flagged: float
    expected_flagged: float
    latency_ms: float
    matched_rules: list[str]
    missed_rules: list[str]
    false_positive_rules: list[str]


class BenchmarkReport(BaseModel):
    synthetic_notice: str = "All benchmark claims and ground truths are synthetic test data."
    total_claims: int
    avg_precision: float
    avg_recall: float
    avg_f1: float
    total_predicted_flagged: float
    total_expected_flagged: float
    avg_latency_ms: float
    claims: list[BenchmarkClaimResult]

