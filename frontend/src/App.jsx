import React, { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  FileText,
  FlaskConical,
  Loader2,
  Play,
  Printer,
  ShieldAlert,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { api } from './api'

const formatINR = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })}`

const SEVERITY_STYLES = {
  high: 'bg-rose-100 text-rose-800 border-rose-200',
  medium: 'bg-amber-100 text-amber-800 border-amber-200',
  low: 'bg-sky-100 text-sky-800 border-sky-200',
  advisory: 'bg-purple-100 text-purple-800 border-purple-200',
}

export default function App() {
  const [activeTab, setActiveTab] = useState('audit') // 'audit' | 'benchmark'
  const [useCache, setUseCache] = useState(true)
  const [includeAdvisory, setIncludeAdvisory] = useState(false)

  // Samples & inputs
  const [samples, setSamples] = useState([])
  const [selectedClaimId, setSelectedClaimId] = useState('')
  const [billText, setBillText] = useState('')
  const [policyText, setPolicyText] = useState('')
  const [leftView, setLeftView] = useState('structured') // 'structured' | 'raw_bill' | 'policy'

  // Pipeline state
  const [stage, setStage] = useState('idle') // 'idle' | 'extracting' | 'auditing' | 'letter'
  const [error, setError] = useState('')
  const [extractedBill, setExtractedBill] = useState(null)
  const [extractedPolicy, setExtractedPolicy] = useState(null)
  const [cacheInfo, setCacheInfo] = useState(null)
  const [auditResult, setAuditResult] = useState(null)

  // Dispute Letter modal
  const [letterOpen, setLetterOpen] = useState(false)
  const [letterText, setLetterText] = useState('')
  const [copied, setCopied] = useState(false)

  // Benchmark state
  const [benchLoading, setBenchLoading] = useState(false)
  const [benchReport, setBenchReport] = useState(null)

  useEffect(() => {
    api
      .listSamples()
      .then((list) => {
        setSamples(list)
        if (list.length > 0) {
          const defaultSample =
            list.find((s) => s.claim_id === 'claim_02_room_rent_prop_deduction') || list[0]
          loadSample(defaultSample.claim_id)
        }
      })
      .catch((err) => setError(`Failed to load samples: ${err.message}`))
  }, [])

  async function loadSample(claimId) {
    setError('')
    setSelectedClaimId(claimId)
    setExtractedBill(null)
    setExtractedPolicy(null)
    setAuditResult(null)
    setCacheInfo(null)
    setLetterText('')
    try {
      const data = await api.getSample(claimId)
      setBillText(data.bill_text)
      setPolicyText(data.policy_text)
      await runFullAudit(data.bill_text, data.policy_text, claimId)
    } catch (err) {
      setError(`Could not load sample: ${err.message}`)
    }
  }

  async function runFullAudit(
    customBill = billText,
    customPolicy = policyText,
    claimId = selectedClaimId || null,
  ) {
    if (!customBill.trim() || !customPolicy.trim()) {
      setError('Both hospital bill text and policy summary are required.')
      return
    }
    setError('')
    setAuditResult(null)
    setStage('extracting')
    try {
      const ext = await api.extract({
        bill_text: customBill,
        policy_text: customPolicy,
        claim_id: claimId || null,
        use_cache: useCache,
      })
      setExtractedBill(ext.bill)
      setExtractedPolicy(ext.policy)
      setCacheInfo({ bill: ext.bill_cached, policy: ext.policy_cached })
      setLeftView('structured')

      setStage('auditing')
      const aud = await api.audit({
        bill: ext.bill,
        policy: ext.policy,
        include_advisory: includeAdvisory,
        claim_id: claimId || null,
        use_cache: useCache,
      })
      setAuditResult(aud)
    } catch (err) {
      setError(err.message || 'Audit pipeline failed.')
    } finally {
      setStage('idle')
    }
  }

  async function handleGenerateLetter() {
    if (!extractedBill || !extractedPolicy || !auditResult) return
    setError('')
    setStage('letter')
    try {
      const res = await api.letter({
        bill: extractedBill,
        policy: extractedPolicy,
        audit: auditResult,
        claim_id: selectedClaimId || null,
        use_cache: useCache,
      })
      setLetterText(res.letter)
      setLetterOpen(true)
    } catch (err) {
      setError(`Dispute letter generation failed: ${err.message}`)
    } finally {
      setStage('idle')
    }
  }

  async function handleUpload(e, target) {
    const file = e.target.files?.[0]
    if (!file) return
    setError('')
    try {
      const res = await api.uploadFile(file)
      setSelectedClaimId('')
      if (target === 'bill') {
        setBillText(res.text)
        setLeftView('raw_bill')
      } else {
        setPolicyText(res.text)
        setLeftView('policy')
      }
    } catch (err) {
      setError(`Upload failed: ${err.message}`)
    } finally {
      e.target.value = ''
    }
  }

  async function handleRunBenchmark() {
    setError('')
    setBenchLoading(true)
    try {
      const rep = await api.benchmark(useCache)
      setBenchReport(rep)
    } catch (err) {
      setError(`Benchmark failed: ${err.message}`)
    } finally {
      setBenchLoading(false)
    }
  }

  const flaggedLineMap = useMemo(() => {
    const map = {}
    if (!auditResult?.findings) return map
    for (const f of auditResult.findings) {
      for (const lid of f.line_ids || []) {
        if (!map[lid]) map[lid] = []
        map[lid].push(f)
      }
    }
    return map
  }, [auditResult])

  const copyLetter = () => {
    navigator.clipboard.writeText(letterText)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Top Navbar */}
      <header className="no-print sticky top-0 z-20 bg-white border-b border-slate-200 px-6 py-3 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-lg">
            B
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-slate-900">BillAudit AI</h1>
            <p className="text-xs text-slate-500">Indian Hospital Bill &amp; Policy Auditor</p>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg">
          <button
            onClick={() => setActiveTab('audit')}
            className={`px-3.5 py-1.5 rounded-md text-sm font-medium transition ${
              activeTab === 'audit'
                ? 'bg-white text-indigo-700 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Audit Workspace
          </button>
          <button
            onClick={() => setActiveTab('benchmark')}
            className={`px-3.5 py-1.5 rounded-md text-sm font-medium transition flex items-center gap-1.5 ${
              activeTab === 'benchmark'
                ? 'bg-white text-indigo-700 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <FlaskConical className="w-4 h-4" />
            Benchmark
          </button>
        </nav>

        {/* Controls: Live/Cached Toggle + Advisory + Run */}
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={includeAdvisory}
              onChange={(e) => setIncludeAdvisory(e.target.checked)}
              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            Advisory LLM Pass
          </label>

          <button
            onClick={() => setUseCache((v) => !v)}
            title="Toggle between instant offline cache and live Gemini API calls"
            className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition flex items-center gap-1.5 ${
              useCache
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-amber-50 text-amber-800 border-amber-300'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${useCache ? 'bg-emerald-500' : 'bg-amber-500'}`}
            />
            {useCache ? 'Cached (Offline)' : 'Live Gemini LLM'}
          </button>

          {activeTab === 'audit' && (
            <button
              onClick={() => runFullAudit()}
              disabled={stage !== 'idle'}
              className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1.5 shadow-sm transition"
            >
              {stage !== 'idle' ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              Run Audit
            </button>
          )}
        </div>
      </header>

      {/* Error Banner */}
      {error && (
        <div className="no-print mx-6 mt-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError('')} className="text-rose-500 hover:text-rose-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Main Content */}
      {activeTab === 'audit' ? (
        <main className="no-print flex-1 p-6 grid grid-cols-1 lg:grid-cols-12 gap-6 max-w-[1600px] w-full mx-auto">
          {/* LEFT PANE: Sample Loader, Bill & Policy Viewer */}
          <section className="lg:col-span-6 flex flex-col gap-4 bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
              <div className="flex-1 min-w-[220px]">
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  1-Click Synthetic Claim Sample
                </label>
                <select
                  value={selectedClaimId}
                  onChange={(e) => e.target.value && loadSample(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">-- Custom / Uploaded Claim --</option>
                  {samples.map((s) => (
                    <option key={s.claim_id} value={s.claim_id}>
                      {s.title} {s.is_clean ? '(Clean)' : `(Flagged: ${formatINR(s.expected_total_flagged)})`}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-2 pt-4">
                <label className="cursor-pointer px-2.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1">
                  <Upload className="w-3.5 h-3.5" />
                  Bill PDF/TXT
                  <input
                    type="file"
                    accept=".txt,.pdf,.json"
                    onChange={(e) => handleUpload(e, 'bill')}
                    className="hidden"
                  />
                </label>
                <label className="cursor-pointer px-2.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1">
                  <Upload className="w-3.5 h-3.5" />
                  Policy PDF/TXT
                  <input
                    type="file"
                    accept=".txt,.pdf,.json"
                    onChange={(e) => handleUpload(e, 'policy')}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            {/* Sub-tabs */}
            <div className="flex items-center justify-between">
              <div className="flex gap-1 bg-slate-100 p-1 rounded-lg text-xs font-medium">
                <button
                  onClick={() => setLeftView('structured')}
                  className={`px-3 py-1 rounded-md ${
                    leftView === 'structured' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                  }`}
                >
                  Itemized Bill ({extractedBill?.line_items?.length || 0})
                </button>
                <button
                  onClick={() => setLeftView('raw_bill')}
                  className={`px-3 py-1 rounded-md ${
                    leftView === 'raw_bill' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                  }`}
                >
                  Raw Bill Text
                </button>
                <button
                  onClick={() => setLeftView('policy')}
                  className={`px-3 py-1 rounded-md ${
                    leftView === 'policy' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-600'
                  }`}
                >
                  Policy Terms
                </button>
              </div>
              {cacheInfo && (
                <span className="text-[11px] text-slate-500">
                  Extraction: {cacheInfo.bill ? 'Cached' : 'Live Gemini'}
                </span>
              )}
            </div>

            {/* Left View Body */}
            {leftView === 'structured' && (
              <div className="flex-1 overflow-auto">
                {extractedBill ? (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs">
                      <div>
                        <span className="text-slate-500 block">Patient</span>
                        <span className="font-semibold">{extractedBill.patient}</span>
                      </div>
                      <div>
                        <span className="text-slate-500 block">Hospital</span>
                        <span className="font-semibold">{extractedBill.hospital_name}</span>
                      </div>
                      <div>
                        <span className="text-slate-500 block">Stay</span>
                        <span className="font-semibold">
                          {extractedBill.total_days}d ({extractedBill.room_type})
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-500 block">Room Cap</span>
                        <span className="font-semibold">
                          {extractedPolicy ? `${formatINR(extractedPolicy.room_rent_cap_per_day)}/day` : '—'}
                        </span>
                      </div>
                    </div>

                    <table className="w-full text-xs border-collapse">
                      <thead>
                        <tr className="border-b border-slate-200 text-slate-500 text-left">
                          <th className="py-2 px-2">ID</th>
                          <th className="py-2 px-2">Description</th>
                          <th className="py-2 px-2">Cat</th>
                          <th className="py-2 px-2 text-right">Qty</th>
                          <th className="py-2 px-2 text-right">Rate</th>
                          <th className="py-2 px-2 text-right">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {extractedBill.line_items.map((item) => {
                          const flags = flaggedLineMap[item.id] || []
                          const isFlagged = flags.length > 0
                          return (
                            <tr
                              key={item.id}
                              className={`border-b border-slate-100 ${
                                isFlagged ? 'bg-rose-50/80' : 'hover:bg-slate-50'
                              }`}
                            >
                              <td className="py-2 px-2 font-mono font-semibold text-slate-700">
                                {item.id}
                              </td>
                              <td className="py-2 px-2">
                                <div className="font-medium text-slate-900">{item.description}</div>
                                <div className="text-[11px] text-slate-500">{item.date}</div>
                                {isFlagged && (
                                  <div className="flex flex-wrap gap-1 mt-1">
                                    {flags.map((f, i) => (
                                      <span
                                        key={i}
                                        className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-semibold"
                                      >
                                        {f.rule}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </td>
                              <td className="py-2 px-2 text-slate-600">{item.category}</td>
                              <td className="py-2 px-2 text-right">{item.qty}</td>
                              <td className="py-2 px-2 text-right">{formatINR(item.unit_price)}</td>
                              <td className="py-2 px-2 text-right font-semibold">
                                {formatINR(item.amount)}
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="h-64 flex items-center justify-center text-sm text-slate-400">
                    {stage === 'extracting' ? 'Extracting structured line items...' : 'Select a sample or run audit.'}
                  </div>
                )}
              </div>
            )}

            {leftView === 'raw_bill' && (
              <textarea
                value={billText}
                onChange={(e) => {
                  setBillText(e.target.value)
                  setSelectedClaimId('')
                }}
                rows={18}
                className="w-full flex-1 font-mono text-xs p-3 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                placeholder="Paste itemized hospital bill text..."
              />
            )}

            {leftView === 'policy' && (
              <textarea
                value={policyText}
                onChange={(e) => {
                  setPolicyText(e.target.value)
                  setSelectedClaimId('')
                }}
                rows={18}
                className="w-full flex-1 font-mono text-xs p-3 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                placeholder="Paste health insurance policy summary..."
              />
            )}
          </section>

          {/* RIGHT PANE: Summary Cards, Findings & Dispute Letter */}
          <section className="lg:col-span-6 flex flex-col gap-4">
            {/* Stage Progress Bar */}
            {stage !== 'idle' && (
              <div className="bg-indigo-50 border border-indigo-200 rounded-xl px-4 py-3 flex items-center gap-3 text-sm text-indigo-800">
                <Loader2 className="w-4 h-4 animate-spin text-indigo-600" />
                <span className="font-medium">
                  {stage === 'extracting' && 'Stage 1/2: Extracting structured bill & policy JSON...'}
                  {stage === 'auditing' && 'Stage 2/2: Running deterministic Indian billing rules...'}
                  {stage === 'letter' && 'Stage 3: Drafting grounded dispute & appeal letter...'}
                </span>
              </div>
            )}

            {/* Summary Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                <span className="text-xs font-medium text-slate-500">Total Billed</span>
                <p className="text-xl font-bold text-slate-900 mt-1">
                  {auditResult ? formatINR(auditResult.total_billed) : '—'}
                </p>
              </div>
              <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                <span className="text-xs font-medium text-slate-500">Valid Payable</span>
                <p className="text-xl font-bold text-indigo-700 mt-1">
                  {auditResult ? formatINR(auditResult.valid_payable) : '—'}
                </p>
              </div>
              <div className="bg-emerald-50 rounded-xl border border-emerald-200 p-4 shadow-sm">
                <span className="text-xs font-medium text-emerald-700">Recoverable</span>
                <p className="text-xl font-bold text-emerald-800 mt-1">
                  {auditResult ? formatINR(auditResult.recoverable_amount) : '—'}
                </p>
              </div>
              <div className="bg-amber-50 rounded-xl border border-amber-200 p-4 shadow-sm">
                <span className="text-xs font-medium text-amber-800">Patient Liability</span>
                <p className="text-xl font-bold text-amber-900 mt-1">
                  {auditResult ? formatINR(auditResult.patient_liability) : '—'}
                </p>
              </div>
            </div>

            {/* Findings Panel */}
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex-1 flex flex-col gap-3">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="w-5 h-5 text-indigo-600" />
                  <h2 className="font-semibold text-slate-900">
                    Audit Findings ({auditResult?.findings?.length || 0})
                  </h2>
                </div>
                <button
                  onClick={handleGenerateLetter}
                  disabled={!auditResult || stage !== 'idle'}
                  className="px-3.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white text-xs font-semibold flex items-center gap-1.5 transition"
                >
                  <FileText className="w-3.5 h-3.5" />
                  Generate Dispute Letter
                </button>
              </div>

              {!auditResult ? (
                <div className="py-16 text-center text-sm text-slate-400">
                  Run an audit to view deterministic findings and policy citations.
                </div>
              ) : auditResult.findings.length === 0 ? (
                <div className="py-12 flex flex-col items-center justify-center text-center gap-2 text-emerald-700 bg-emerald-50/60 rounded-lg border border-emerald-100">
                  <CheckCircle2 className="w-8 h-8 text-emerald-600" />
                  <p className="font-semibold">Clean Claim — No Discrepancies Found</p>
                  <p className="text-xs text-emerald-600 max-w-md">
                    All billed line items comply with room-rent caps, reference tariffs, and policy terms.
                  </p>
                </div>
              ) : (
                <div className="space-y-3 overflow-auto max-h-[540px] pr-1">
                  {auditResult.findings.map((f, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-slate-200 p-3.5 hover:border-slate-300 transition bg-slate-50/40"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                              SEVERITY_STYLES[f.severity] || SEVERITY_STYLES.medium
                            }`}
                          >
                            {f.severity}
                          </span>
                          <span className="font-semibold text-sm text-slate-900">{f.rule}</span>
                          {f.line_ids?.length > 0 && (
                            <span className="text-xs font-mono bg-slate-200/70 text-slate-700 px-1.5 py-0.5 rounded">
                              {f.line_ids.join(', ')}
                            </span>
                          )}
                        </div>
                        <span className="font-bold text-sm text-rose-700">
                          {formatINR(f.rupee_impact)}
                        </span>
                      </div>
                      <p className="text-xs text-slate-700 leading-relaxed">{f.explanation}</p>
                      <div className="mt-2 text-[11px] font-medium text-indigo-700 bg-indigo-50 inline-block px-2 py-0.5 rounded">
                        Citation: {f.policy_clause}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Optional Advisory Items */}
              {auditResult?.advisory_findings?.length > 0 && (
                <div className="mt-2 pt-3 border-t border-slate-200 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-purple-800">
                    <Sparkles className="w-3.5 h-3.5" />
                    Advisory (Suspicious but Unverified — Not Counted in Totals)
                  </div>
                  {auditResult.advisory_findings.map((af, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-purple-200 bg-purple-50/50 p-3 text-xs text-purple-900"
                    >
                      <span className="font-semibold">{af.rule}:</span> {af.explanation}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </main>
      ) : (
        /* BENCHMARK TAB */
        <main className="no-print flex-1 p-6 max-w-[1400px] w-full mx-auto space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-bold text-slate-900">
                  Audit Engine Benchmark (10 Synthetic Claims)
                </h2>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-800 border border-amber-200">
                  Synthetic Test Data
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Runs all 10 claims in <code>/samples</code> end-to-end and compares detected rules &amp; flagged ₹ against <code>ground_truth.json</code>.
              </p>
            </div>
            <button
              onClick={handleRunBenchmark}
              disabled={benchLoading}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2 shadow-sm"
            >
              {benchLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              Run Benchmark
            </button>
          </div>

          {benchReport && (
            <>
              {/* Headline Metrics Bar */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <span className="text-xs text-slate-500 font-medium">Avg Precision</span>
                  <p className="text-2xl font-bold text-emerald-700 mt-1">
                    {(benchReport.avg_precision * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <span className="text-xs text-slate-500 font-medium">Avg Recall</span>
                  <p className="text-2xl font-bold text-indigo-700 mt-1">
                    {(benchReport.avg_recall * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <span className="text-xs text-slate-500 font-medium">Flagged ₹ vs Ground Truth</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">
                    {formatINR(benchReport.total_predicted_flagged)}{' '}
                    <span className="text-xs font-normal text-slate-500">
                      / {formatINR(benchReport.total_expected_flagged)}
                    </span>
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <span className="text-xs text-slate-500 font-medium">Avg Latency / Claim</span>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {benchReport.avg_latency_ms.toFixed(1)} ms
                  </p>
                </div>
              </div>

              {/* Per-Claim Table */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
                <table className="w-full text-xs text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <th className="py-3 px-4">Claim</th>
                      <th className="py-3 px-3">Type</th>
                      <th className="py-3 px-3 text-right">Precision</th>
                      <th className="py-3 px-3 text-right">Recall</th>
                      <th className="py-3 px-3 text-right">Flagged ₹</th>
                      <th className="py-3 px-3 text-right">Ground Truth ₹</th>
                      <th className="py-3 px-3 text-right">Latency</th>
                      <th className="py-3 px-4">Matched Rules</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchReport.claims.map((c) => (
                      <tr key={c.claim_id} className="border-b border-slate-100 hover:bg-slate-50">
                        <td className="py-2.5 px-4 font-medium text-slate-900">
                          {c.title}
                          <div className="text-[10px] font-mono text-slate-400">{c.claim_id}</div>
                        </td>
                        <td className="py-2.5 px-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                              c.is_clean
                                ? 'bg-emerald-100 text-emerald-800'
                                : 'bg-rose-100 text-rose-800'
                            }`}
                          >
                            {c.is_clean ? 'Clean' : 'Error'}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold">
                          {(c.precision * 100).toFixed(0)}%
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold">
                          {(c.recall * 100).toFixed(0)}%
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold">
                          {formatINR(c.predicted_flagged)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-600">
                          {formatINR(c.expected_flagged)}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-500">
                          {c.latency_ms.toFixed(1)} ms
                        </td>
                        <td className="py-2.5 px-4">
                          {c.matched_rules.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {c.matched_rules.map((r, i) => (
                                <span
                                  key={i}
                                  className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px]"
                                >
                                  {r}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="text-slate-400">None (clean)</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </main>
      )}

      {/* Dispute Letter Modal */}
      {letterOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-3xl w-full max-h-[90vh] flex flex-col shadow-xl border border-slate-200">
            <div className="no-print px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-bold text-slate-900">Formal Dispute &amp; Appeal Letter</h3>
              <div className="flex items-center gap-2">
                <button
                  onClick={copyLetter}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium flex items-center gap-1.5"
                >
                  <Copy className="w-3.5 h-3.5" />
                  {copied ? 'Copied!' : 'Copy Text'}
                </button>
                <button
                  onClick={() => window.print()}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium flex items-center gap-1.5"
                >
                  <Printer className="w-3.5 h-3.5" />
                  Print / Save PDF
                </button>
                <button
                  onClick={() => setLetterOpen(false)}
                  className="p-1 text-slate-400 hover:text-slate-700"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>
            <div className="p-6 overflow-auto whitespace-pre-wrap font-serif text-sm leading-relaxed text-slate-800">
              {letterText}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
