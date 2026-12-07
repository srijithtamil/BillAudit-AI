# BillAudit AI

**BillAudit AI** is an automated medical bill & health-insurance policy auditor built for Indian hospitals, TPA desks, clinics, and patients. It extracts itemized hospital bills and policy terms into strict Pydantic v2 schemas using Gemini, runs a **100% deterministic Python audit engine** (zero LLM math) to detect Indian-specific billing errors and policy deductions, and drafts a grounded dispute/appeal letter citing exact policy clauses and bill line IDs.

## Architecture

```mermaid
flowchart LR
    Input["Bill & Policy (Sample / Text / PDF)"] --> Stage1["Stage 1: LLM Extractor (Gemini JSON Schema + Retry)"]
    Stage1 --> Cache[("Disk Cache (/backend/cache)")]
    Stage1 --> Stage2["Stage 2: Deterministic Audit Engine (Python)"]
    Ref["/samples/reference_prices.json"] --> Stage2
    Stage2 --> Rules["6 Rules: Duplicate, Unbundling, Non-Payable, Room-Rent Prop. Deduction, Sub-Limit & Co-Pay, Upcoding"]
    Rules --> Stage3["Stage 3: Grounded Dispute Letter (Gemini / Template)"]
    Stage2 --> UI["React + Vite + Tailwind Split-Screen UI & Benchmark Tab"]
    Stage3 --> UI
```

## How It Works
1. **Stage 1 — Schema-Constrained Extraction (`backend/app/extractor.py`)**: Gemini (`gemini-3.5-flash` via `GeminiClient`) converts raw hospital bill text/PDF and policy summaries into strict Pydantic v2 models (`HospitalBill`, `PolicyTerms`), retrying once on schema validation failure. Results are cached on disk under `backend/cache/` for instant offline demos.
2. **Stage 2 — Deterministic Audit Engine (`backend/app/audit_engine.py`)**: All rupee calculations run in pure Python with zero LLM math across 6 rules:
   - `duplicate_charge`: identical normalized item, date, and amount
   - `unbundling`: nursing, RMO/diet/housekeeping, or OT/anaesthesia billed separately alongside room rent or all-inclusive packages
   - `non_payable_consumable`: IRDAI/policy non-payable items (gloves, masks, registration, admission kit, etc.)
   - `upcoding_price_outlier`: unit prices exceeding `/samples/reference_prices.json` thresholds
   - `room_rent_proportionate_deduction`: room rent cap breach + proportionate deduction on associate medical charges
   - `sub_limit_breach` & `copay`: category sub-limits and mandatory co-payment
   - **Optional Advisory LLM Pass (`generate_advisory_findings`)**: When enabled in the UI, Gemini flags at most 2 suspicious-but-unverified items marked `severity="advisory"` with `rupee_impact=0.0`, never counted in financial totals.
3. **Stage 3 — Grounded Dispute Letter (`backend/app/letter_generator.py`)**: Drafts a formal appeal letter citing only verified line IDs, rupee amounts, and policy clauses from the structured audit result.

## Quick Start

### Prerequisites
- Python 3.11+ (`fastapi`, `uvicorn`, `pydantic`, `httpx`, `pypdf`, `python-dotenv`, `python-multipart`, `pytest`)
- Node.js 18+ & npm
- `.env` in project root with `GEMINI_API_KEY=...`

### One-Line Run

**Windows PowerShell:**
```powershell
Start-Process python -ArgumentList "-m uvicorn app.main:app --app-dir backend --port 8000"; cd frontend; npm run dev -- --port 5173
```

**Or using `make`:**
```bash
make dev
```

- **Frontend UI**: http://localhost:5173
- **Backend API**: http://localhost:8000/api/health

> **Demo Reliability**: Use the **Cached (Offline)** / **Live Gemini LLM** toggle in the top bar. Cached mode runs offline and instantaneously using disk-cached extractions in `backend/cache/`.

## Benchmark Results (10 Synthetic Claims)

> **Note**: All benchmark claims and ground truths in `/samples` are **synthetic test data**.

| Metric | Value (Cached Mode) |
| :--- | :--- |
| Claims Evaluated | 10 (3 clean, 7 multi-error) |
| Average Precision | **100.0%** |
| Average Recall | **100.0%** |
| Average F1 | **100.0%** |
| Total Rupees Flagged vs Ground Truth | **₹2,72,362.50 / ₹2,72,362.50** |
| Average Latency per Claim | **14.71 ms** |

<details>
<summary>Per-Claim Breakdown</summary>

| Claim ID | Type | Precision | Recall | Flagged ₹ | Ground Truth ₹ | Latency |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `claim_01_clean_appendectomy` | Clean | 100% | 100% | ₹0 | ₹0 | 11.93 ms |
| `claim_02_room_rent_prop_deduction` | Error | 100% | 100% | ₹34,725 | ₹34,725 | 32.51 ms |
| `claim_03_duplicate_and_consumables` | Error | 100% | 100% | ₹10,500 | ₹10,500 | 9.69 ms |
| `claim_04_cardiac_stent_upcoding` | Error | 100% | 100% | ₹63,125 | ₹63,125 | 8.09 ms |
| `claim_05_cataract_sublimit` | Error | 100% | 100% | ₹16,100 | ₹16,100 | 7.63 ms |
| `claim_06_clean_dengue_ward` | Clean | 100% | 100% | ₹0 | ₹0 | 18.65 ms |
| `claim_07_ortho_tkr_multi_error` | Error | 100% | 100% | ₹95,900 | ₹95,900 | 17.89 ms |
| `claim_08_maternity_unbundling` | Error | 100% | 100% | ₹36,320 | ₹36,320 | 23.28 ms |
| `claim_09_icu_copay_diagnostics` | Error | 100% | 100% | ₹15,692.50 | ₹15,692.50 | 7.91 ms |
| `claim_10_clean_gallbladder` | Clean | 100% | 100% | ₹0 | ₹0 | 9.54 ms |

</details>

## Limitations
- **Synthetic Data**: The 10 claims and `reference_prices.json` are synthetic Indian hospital scenarios created for demonstration and evaluation; real-world hospital bills vary widely in layout and terminology.
- **No OCR for Scanned Images**: PDF upload supports text-based PDFs via `pypdf`; scanned image PDFs or photos require an OCR pre-processing step.
- **Rule Coverage**: Proportionate deduction and unbundling heuristics cover common IRDAI/TPA patterns (room rent, nursing, package components, consumables) and do not replace certified medical coding or legal advice.
- **Live LLM Latency & Quotas**: Live Gemini extraction and letter generation depend on network connectivity and API rate limits; use Cached mode for offline/deterministic demos.
