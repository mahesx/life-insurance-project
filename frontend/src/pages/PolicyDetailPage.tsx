import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { DocumentDetail } from '../types/api'
import { CoverageBadge, ReviewStatusBadge } from '../components/UI'

export function PolicyDetailPage() {
  const { id } = useParams()
  const [detail, setDetail] = useState<DocumentDetail | null>(null)
  const [selectedPage, setSelectedPage] = useState(1)
  const [highlightText, setHighlightText] = useState<string | null>(null)
  const [reviewComment, setReviewComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  const load = (versionId?: number) => {
    if (!id) return
    const q = versionId ? `?version_id=${versionId}` : ''
    api.get<DocumentDetail>(`/api/documents/${id}${q}`).then((d) => {
      setDetail(d)
      if (d.pages.length > 0) setSelectedPage(d.pages[0].page_number)
    })
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  const submitReview = async (status: 'approved' | 'needs_correction' | 'rejected') => {
    if (!detail?.extraction) return
    setBusy(true)
    setMsg(null)
    try {
      await api.post(`/api/extractions/${detail.extraction.id}/review`, {
        human_review_status: status,
        reviewer: 'local_analyst',
        comment: reviewComment || `Marked ${status} from Evidence Viewer`,
      })
      setMsg(`Review recorded: ${status.replace('_', ' ')}.`)
      setReviewComment('')
      load(detail.selected_version_id || undefined)
    } finally {
      setBusy(false)
    }
  }

  const reviewMapping = async (mappingId: number, status: 'approved' | 'rejected') => {
    await api.post(`/api/mappings/${mappingId}/review`, {
      approval_status: status,
      reviewer: 'local_analyst',
    })
    load(detail?.selected_version_id || undefined)
  }

  const reExtract = async () => {
    if (!detail) return
    setBusy(true)
    try {
      const res = await api.post<{ extraction_method: string }>(`/api/documents/${detail.document.id}/re-extract`)
      setMsg(`Re-extraction completed using ${res.extraction_method}.`)
      load()
    } finally {
      setBusy(false)
    }
  }

  if (!detail) return <div className="p-6 text-sm text-slate-500">Loading policy evidence viewer...</div>

  const ext = detail.extraction
  const currentPage = detail.pages.find((p) => p.page_number === selectedPage) || detail.pages[0]

  const renderHighlightedText = (text: string) => {
    if (!highlightText) return text
    const idx = text.toLowerCase().indexOf(highlightText.toLowerCase().slice(0, 60))
    if (idx === -1) return text
    const matchLen = Math.min(highlightText.length, text.length - idx)
    return (
      <>
        {text.slice(0, idx)}
        <mark className="bg-amber-200 text-slate-900 px-0.5 rounded">{text.slice(idx, idx + matchLen)}</mark>
        {text.slice(idx + matchLen)}
      </>
    )
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/policies" className="p-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50">
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="text-lg font-semibold text-slate-900">{detail.document.title}</h1>
              {detail.document.is_sample && (
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800 border border-amber-200">
                  SYNTHETIC SAMPLE
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {detail.document.payer_name} &middot; Policy ID:{' '}
              <span className="font-mono">{detail.document.policy_identifier || '—'}</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <select
            value={detail.selected_version_id || ''}
            onChange={(e) => load(Number(e.target.value))}
            className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-white"
          >
            {detail.versions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.version_label || `v${v.version_number}`} {v.is_current ? '(current)' : '(historical)'}
              </option>
            ))}
          </select>
          <button
            onClick={reExtract}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Re-extract
          </button>
          <a
            href={`/api/documents/${detail.document.id}/download?version_id=${detail.selected_version_id || ''}`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-xl bg-blue-600 text-white hover:bg-blue-700"
          >
            <Download className="w-3.5 h-3.5" /> Original File
          </a>
          {detail.document.source_url && (
            <a
              href={detail.document.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            >
              <ExternalLink className="w-3.5 h-3.5" /> Source URL
            </a>
          )}
        </div>
      </div>

      {msg && (
        <div className="mb-4 px-3.5 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
          {msg}
        </div>
      )}

      {/* Split Pane Evidence Viewer */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {/* Left: Structured Extraction + Evidence + Review */}
        <div className="space-y-5">
          {!ext ? (
            <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-500">
              No extraction exists for this version yet. Click Re-extract to process.
            </div>
          ) : (
            <>
              <div className="bg-white border border-slate-200 rounded-xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-4 border-b border-slate-100">
                  <div className="flex items-center gap-2">
                    <CoverageBadge value={ext.coverage_decision} />
                    <ReviewStatusBadge value={ext.human_review_status} />
                  </div>
                  <div className="text-[11px] text-slate-500 flex items-center gap-3 tabular-nums">
                    <span>Engine: <strong className="text-slate-700">{ext.extraction_method}</strong></span>
                    <span>Conf: <strong className="text-slate-700">{formatPct(ext.extraction_confidence)}</strong></span>
                    <span>Schema: <strong className={ext.schema_valid ? 'text-emerald-700' : 'text-rose-700'}>{ext.schema_valid ? 'Valid' : 'Invalid'}</strong></span>
                  </div>
                </div>

                <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 text-xs">
                  <div>
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Medical Service</dt>
                    <dd className="text-slate-900 font-medium mt-0.5">{ext.medical_service_name || 'null'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Prior Authorization</dt>
                    <dd className="text-slate-900 font-medium mt-0.5">{ext.prior_authorization_required || 'null'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Effective Date</dt>
                    <dd className="text-slate-900 font-medium mt-0.5">{ext.effective_date || 'null'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Publication / Updated</dt>
                    <dd className="text-slate-900 font-medium mt-0.5">
                      {ext.publication_date || 'null'} / {ext.last_updated_date || 'null'}
                    </dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Procedure Code Refs (Codes Only)</dt>
                    <dd className="flex flex-wrap gap-1.5 mt-1">
                      {ext.procedure_code_references.length === 0 ? (
                        <span className="text-slate-400">None extracted</span>
                      ) : (
                        ext.procedure_code_references.map((c) => (
                          <span key={c} className="font-mono px-2 py-0.5 bg-slate-100 text-slate-800 rounded border border-slate-200">
                            {c}
                          </span>
                        ))
                      )}
                    </dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Diagnosis Code Refs</dt>
                    <dd className="flex flex-wrap gap-1.5 mt-1">
                      {ext.diagnosis_code_references.length === 0 ? (
                        <span className="text-slate-400">None extracted</span>
                      ) : (
                        ext.diagnosis_code_references.map((c) => (
                          <span key={c} className="font-mono px-2 py-0.5 bg-cyan-50 text-cyan-800 rounded border border-cyan-200">
                            {c}
                          </span>
                        ))
                      )}
                    </dd>
                  </div>
                  <div className="sm:col-span-2">
                    <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Frequency Limitations</dt>
                    <dd className="text-slate-800 mt-0.5">{ext.frequency_limitations || 'null'}</dd>
                  </div>
                  {ext.clinical_criteria.length > 0 && (
                    <div className="sm:col-span-2">
                      <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Clinical Criteria</dt>
                      <dd className="mt-1 space-y-1">
                        {ext.clinical_criteria.map((c, i) => (
                          <div key={i} className="text-slate-700 bg-slate-50 px-2.5 py-1.5 rounded border border-slate-100">{c}</div>
                        ))}
                      </dd>
                    </div>
                  )}
                  {ext.modifier_rules.length > 0 && (
                    <div className="sm:col-span-2">
                      <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Modifier Rules</dt>
                      <dd className="mt-1 space-y-1">
                        {ext.modifier_rules.map((m, i) => (
                          <div key={i} className="text-slate-700 bg-orange-50/50 px-2.5 py-1.5 rounded border border-orange-100">{m}</div>
                        ))}
                      </dd>
                    </div>
                  )}
                  {ext.billing_rules.length > 0 && (
                    <div className="sm:col-span-2">
                      <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Billing Rules</dt>
                      <dd className="mt-1 space-y-1">
                        {ext.billing_rules.map((b, i) => (
                          <div key={i} className="text-slate-700 bg-slate-50 px-2.5 py-1.5 rounded border border-slate-100">{b}</div>
                        ))}
                      </dd>
                    </div>
                  )}
                  {ext.exclusions.length > 0 && (
                    <div className="sm:col-span-2">
                      <dt className="text-slate-400 uppercase tracking-wide text-[10px] font-semibold">Exclusions</dt>
                      <dd className="mt-1 space-y-1">
                        {ext.exclusions.map((e, i) => (
                          <div key={i} className="text-rose-800 bg-rose-50/60 px-2.5 py-1.5 rounded border border-rose-100">{e}</div>
                        ))}
                      </dd>
                    </div>
                  )}
                </dl>

                {ext.ai_interpretation && (
                  <div className="mt-4 p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800 block mb-0.5">AI Interpretation (Separate from Extracted Facts)</span>
                    {ext.ai_interpretation}
                  </div>
                )}

                {/* Human Review Controls */}
                <div className="mt-4 pt-4 border-t border-slate-100 space-y-2.5">
                  <label className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 block">
                    Human Extraction Review
                  </label>
                  <input
                    value={reviewComment}
                    onChange={(e) => setReviewComment(e.target.value)}
                    placeholder="Optional reviewer note (logged to audit trail)..."
                    className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      disabled={busy}
                      onClick={() => submitReview('approved')}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Approve Extraction
                    </button>
                    <button
                      disabled={busy}
                      onClick={() => submitReview('needs_correction')}
                      className="px-3 py-1.5 rounded-lg bg-amber-100 text-amber-900 border border-amber-200 text-xs font-medium hover:bg-amber-200"
                    >
                      Flag Needs Correction
                    </button>
                    <button
                      disabled={busy}
                      onClick={() => submitReview('rejected')}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-xs font-medium hover:bg-rose-100"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Reject
                    </button>
                  </div>
                </div>
              </div>

              {/* Service Normalization Mappings */}
              {ext.service_mappings.length > 0 && (
                <div className="bg-white border border-slate-200 rounded-xl p-5">
                  <h2 className="text-sm font-semibold text-slate-900 mb-3">Normalized Service Mappings</h2>
                  <div className="space-y-2.5">
                    {ext.service_mappings.map((m) => (
                      <div key={m.id} className="p-3 rounded-lg border border-slate-200 bg-slate-50/50 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">{m.service_name}</span>
                          <ReviewStatusBadge value={m.approval_status} />
                        </div>
                        <p className="text-slate-600 mt-1">{m.matching_reason}</p>
                        <div className="mt-2 flex items-center justify-between">
                          <span className="text-slate-500 tabular-nums">Match confidence: {formatPct(m.match_confidence)}</span>
                          <div className="flex gap-1.5">
                            <button
                              onClick={() => reviewMapping(m.id, 'approved')}
                              className="px-2 py-1 rounded bg-emerald-600 text-white text-[11px] font-medium"
                            >
                              Approve
                            </button>
                            <button
                              onClick={() => reviewMapping(m.id, 'rejected')}
                              className="px-2 py-1 rounded border border-rose-200 text-rose-700 bg-white text-[11px] font-medium"
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Exact Evidence Cards */}
              <div className="bg-white border border-slate-200 rounded-xl p-5">
                <h2 className="text-sm font-semibold text-slate-900 mb-1">Exact Source Evidence ({ext.evidence.length})</h2>
                <p className="text-xs text-slate-500 mb-3">Click any citation to highlight its verbatim text in the source pane.</p>
                <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                  {ext.evidence.map((ev) => (
                    <button
                      key={ev.id}
                      onClick={() => {
                        if (ev.page_number) setSelectedPage(ev.page_number)
                        setHighlightText(ev.exact_text)
                      }}
                      className="w-full text-left p-3 rounded-lg border border-slate-200 hover:border-cyan-500 hover:bg-cyan-50/30 transition-colors text-xs"
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-mono font-semibold text-cyan-800">{ev.field_name}</span>
                        <div className="flex items-center gap-2 text-[11px]">
                          <span className="text-slate-500">p.{ev.page_number || '?'} &middot; {ev.section_heading || 'Section'}</span>
                          {ev.is_verified_in_source && (
                            <span className="inline-flex items-center gap-0.5 text-emerald-700 font-medium">
                              <ShieldCheck className="w-3 h-3" /> Grounded
                            </span>
                          )}
                        </div>
                      </div>
                      <p className="text-slate-700 leading-relaxed">"{ev.exact_text}"</p>
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Right: Source Document Extracted Text & Tables */}
        <div className="bg-white border border-slate-200 rounded-xl flex flex-col max-h-[900px] sticky top-20">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-slate-900">Source Document Text</span>
            <div className="flex items-center gap-1.5 overflow-x-auto">
              {detail.pages.map((p) => (
                <button
                  key={p.page_number}
                  onClick={() => setSelectedPage(p.page_number)}
                  className={`px-2.5 py-1 rounded text-xs font-medium ${
                    selectedPage === p.page_number
                      ? 'bg-blue-600 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  Page {p.page_number}
                </button>
              ))}
            </div>
          </div>
          {currentPage ? (
            <div className="p-4 overflow-y-auto flex-1 space-y-4">
              {currentPage.section_headings.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {currentPage.section_headings.map((h) => (
                    <span key={h} className="text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                      {h}
                    </span>
                  ))}
                </div>
              )}
              <pre className="whitespace-pre-wrap font-mono text-xs text-slate-800 leading-relaxed bg-slate-50 p-3.5 rounded-lg border border-slate-200">
                {renderHighlightedText(currentPage.text)}
              </pre>
              {currentPage.tables.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-slate-800">Extracted Tables ({currentPage.tables.length})</div>
                  {currentPage.tables.map((tbl, ti) => (
                    <div key={ti} className="overflow-x-auto border border-slate-200 rounded-lg">
                      <table className="w-full text-xs">
                        <tbody>
                          {tbl.map((row, ri) => (
                            <tr key={ri} className={ri === 0 ? 'bg-slate-100 font-semibold' : 'border-t border-slate-100'}>
                              {row.map((cell, ci) => (
                                <td key={ci} className="px-2.5 py-1.5 text-slate-700">{cell}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="p-6 text-xs text-slate-500">No extracted text available.</div>
          )}
        </div>
      </div>
    </div>
  )
}
