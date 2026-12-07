from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pypdf import PdfReader

from .audit_engine import run_deterministic_audit
from .benchmark import run_benchmark
from .extractor import extract_bill, extract_policy
from .letter_generator import generate_advisory_findings, generate_dispute_letter
from .llm_client import GeminiClient, LLMError
from .models import AuditResult, BenchmarkReport, GroundTruth, HospitalBill, PolicyTerms

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"

app = FastAPI(title="BillAudit AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_llm() -> GeminiClient:
    return GeminiClient()


class ExtractRequest(BaseModel):
    bill_text: str
    policy_text: str
    claim_id: str | None = None
    use_cache: bool = True


class ExtractResponse(BaseModel):
    bill: HospitalBill
    policy: PolicyTerms
    bill_cached: bool
    policy_cached: bool


class AuditRequest(BaseModel):
    bill: HospitalBill
    policy: PolicyTerms
    include_advisory: bool = False
    claim_id: str | None = None
    use_cache: bool = True


class LetterRequest(BaseModel):
    bill: HospitalBill
    policy: PolicyTerms
    audit: AuditResult
    claim_id: str | None = None
    use_cache: bool = True


class LetterResponse(BaseModel):
    letter: str
    cached: bool


class BenchmarkRequest(BaseModel):
    use_cache: bool = True


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "BillAudit AI"}


@app.get("/api/samples")
def list_samples() -> list[dict[str, Any]]:
    if not SAMPLES_DIR.exists():
        return []
    out = []
    for cdir in sorted(p for p in SAMPLES_DIR.iterdir() if p.is_dir()):
        gt_path = cdir / "ground_truth.json"
        if gt_path.exists():
            gt = GroundTruth.model_validate_json(gt_path.read_text(encoding="utf-8"))
            out.append(
                {
                    "claim_id": gt.claim_id,
                    "title": gt.title,
                    "is_clean": gt.is_clean,
                    "expected_total_flagged": gt.expected_total_flagged,
                    "notes": gt.notes,
                }
            )
    return out


@app.get("/api/samples/{claim_id}")
def get_sample(claim_id: str) -> dict[str, Any]:
    cdir = SAMPLES_DIR / claim_id
    if not cdir.exists() or not cdir.is_dir():
        raise HTTPException(status_code=404, detail=f"Sample '{claim_id}' not found")
    return {
        "claim_id": claim_id,
        "bill_text": (cdir / "bill.txt").read_text(encoding="utf-8"),
        "policy_text": (cdir / "policy.txt").read_text(encoding="utf-8"),
        "ground_truth": GroundTruth.model_validate_json(
            (cdir / "ground_truth.json").read_text(encoding="utf-8")
        ).model_dump(),
    }


@app.post("/api/extract", response_model=ExtractResponse)
def api_extract(req: ExtractRequest) -> ExtractResponse:
    llm = get_llm()
    try:
        bill, bill_cached = extract_bill(
            req.bill_text, llm=llm, claim_id=req.claim_id, use_cache=req.use_cache
        )
        policy, policy_cached = extract_policy(
            req.policy_text, llm=llm, claim_id=req.claim_id, use_cache=req.use_cache
        )
        return ExtractResponse(
            bill=bill,
            policy=policy,
            bill_cached=bill_cached,
            policy_cached=policy_cached,
        )
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Extraction failed: {exc}") from exc


@app.post("/api/audit", response_model=AuditResult)
def api_audit(req: AuditRequest) -> AuditResult:
    result = run_deterministic_audit(req.bill, req.policy)
    if req.include_advisory:
        llm = get_llm()
        try:
            result.advisory_findings = generate_advisory_findings(
                req.bill,
                req.policy,
                result,
                llm=llm,
                claim_id=req.claim_id,
                use_cache=req.use_cache,
            )
        except LLMError:
            # Advisory pass is optional; deterministic audit still succeeds
            result.advisory_findings = []
    return result


@app.post("/api/letter", response_model=LetterResponse)
def api_letter(req: LetterRequest) -> LetterResponse:
    llm = get_llm()
    try:
        letter, cached = generate_dispute_letter(
            req.bill,
            req.policy,
            req.audit,
            llm=llm,
            claim_id=req.claim_id,
            use_cache=req.use_cache,
        )
        return LetterResponse(letter=letter, cached=cached)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/benchmark", response_model=BenchmarkReport)
def api_benchmark(req: BenchmarkRequest) -> BenchmarkReport:
    llm = get_llm()
    try:
        return run_benchmark(llm=llm, use_cache=req.use_cache)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/upload")
async def api_upload(file: UploadFile = File(...)) -> dict[str, str]:
    content = await file.read()
    filename = (file.filename or "").lower()
    if filename.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
            if not text:
                raise HTTPException(
                    status_code=400,
                    detail="PDF contains no extractable text (scanned image PDFs are not supported without OCR).",
                )
            return {"filename": file.filename or "upload.pdf", "text": text}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {exc}") from exc
    try:
        return {
            "filename": file.filename or "upload.txt",
            "text": content.decode("utf-8", errors="replace"),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read file: {exc}") from exc
