from __future__ import annotations

import time
from pathlib import Path

from .audit_engine import run_deterministic_audit
from .extractor import extract_bill, extract_policy
from .llm_client import LLMClient
from .models import BenchmarkClaimResult, BenchmarkReport, GroundTruth

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


def run_benchmark(llm: LLMClient, use_cache: bool = True) -> BenchmarkReport:
    claim_dirs = sorted([p for p in SAMPLES_DIR.iterdir() if p.is_dir()])
    results: list[BenchmarkClaimResult] = []

    for cdir in claim_dirs:
        claim_id = cdir.name
        bill_text = (cdir / "bill.txt").read_text(encoding="utf-8")
        policy_text = (cdir / "policy.txt").read_text(encoding="utf-8")
        gt = GroundTruth.model_validate_json(
            (cdir / "ground_truth.json").read_text(encoding="utf-8")
        )

        t0 = time.perf_counter()
        bill, _ = extract_bill(bill_text, llm=llm, claim_id=claim_id, use_cache=use_cache)
        policy, _ = extract_policy(
            policy_text, llm=llm, claim_id=claim_id, use_cache=use_cache
        )
        audit = run_deterministic_audit(bill, policy)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        pred_rules = [f.rule for f in audit.findings]
        exp_rules = [ef.rule for ef in gt.expected_findings]

        # Multiset-aware rule matching
        exp_remaining = list(exp_rules)
        matched: list[str] = []
        fp: list[str] = []
        for r in pred_rules:
            if r in exp_remaining:
                matched.append(r)
                exp_remaining.remove(r)
            else:
                fp.append(r)
        missed = exp_remaining

        if not pred_rules and not exp_rules:
            precision, recall, f1 = 1.0, 1.0, 1.0
        else:
            precision = len(matched) / len(pred_rules) if pred_rules else 0.0
            recall = len(matched) / len(exp_rules) if exp_rules else 1.0
            f1 = (
                (2 * precision * recall / (precision + recall))
                if (precision + recall) > 0
                else 0.0
            )

        predicted_flagged = round(sum(f.rupee_impact for f in audit.findings), 2)
        results.append(
            BenchmarkClaimResult(
                claim_id=claim_id,
                title=gt.title,
                is_clean=gt.is_clean,
                precision=round(precision, 4),
                recall=round(recall, 4),
                f1=round(f1, 4),
                predicted_flagged=predicted_flagged,
                expected_flagged=gt.expected_total_flagged,
                latency_ms=latency_ms,
                matched_rules=matched,
                missed_rules=missed,
                false_positive_rules=fp,
            )
        )

    n = len(results) or 1
    return BenchmarkReport(
        total_claims=len(results),
        avg_precision=round(sum(r.precision for r in results) / n, 4),
        avg_recall=round(sum(r.recall for r in results) / n, 4),
        avg_f1=round(sum(r.f1 for r in results) / n, 4),
        total_predicted_flagged=round(sum(r.predicted_flagged for r in results), 2),
        total_expected_flagged=round(sum(r.expected_flagged for r in results), 2),
        avg_latency_ms=round(sum(r.latency_ms for r in results) / n, 2),
        claims=results,
    )
