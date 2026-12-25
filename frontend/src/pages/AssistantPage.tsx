import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, Send, ShieldCheck } from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { AssistantResponse } from '../types/api'
import { CoverageBadge, PageHeader, ReviewStatusBadge } from '../components/UI'

const SAMPLE_PROMPTS = [
  'Which payers require prior authorization for sleep studies?',
  'Compare sleep study coverage across payers.',
  'Which payer policies differ from Medicare?',
  'Show modifier and billing rules across ingested policies.',
]

export function AssistantPage() {
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [history, setHistory] = useState<{ q: string; a: AssistantResponse }[]>([])

  const ask = async (qText: string) => {
    const trimmed = qText.trim()
    if (!trimmed) return
    setBusy(true)
    try {
      const res = await api.post<AssistantResponse>('/api/assistant/ask', { question: trimmed })
      setHistory((prev) => [{ q: trimmed, a: res }, ...prev])
      setQuestion('')
    } finally {
      setBusy(false)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    ask(question)
  }

  return (
    <div>
      <PageHeader
        title="AI Policy Assistant"
        subtitle="Evidence-grounded policy Q&A. Strictly cites retrieved document excerpts and returns 'Insufficient evidence' when unsupported."
      />

      <div className="bg-white border border-slate-200 rounded-xl p-5 mb-5">
        <form onSubmit={handleSubmit} className="flex gap-2.5">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question backed by your ingested payer policies..."
            className="flex-1 px-4 py-2.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-cyan-500/30 focus:border-cyan-600"
          />
          <button
            type="submit"
            disabled={busy || !question.trim()}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
            {busy ? 'Retrieving...' : 'Ask'}
          </button>
        </form>

        <div className="flex flex-wrap gap-2 mt-3">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              onClick={() => ask(p)}
              className="text-xs px-2.5 py-1 rounded-full bg-slate-100 hover:bg-cyan-50 hover:text-cyan-800 text-slate-600 border border-slate-200 transition-colors"
            >
              {p}
            </button>
          ))}
        </div>
      </div>

      {history.length === 0 ? (
        <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center text-sm text-slate-500">
          <Bot className="w-7 h-7 mx-auto mb-2 text-slate-400" />
          Ask any question above to receive a structured 8-part evidence-backed response.
        </div>
      ) : (
        <div className="space-y-5">
          {history.map((item, idx) => (
            <div key={idx} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
              <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
                <div className="font-semibold text-sm text-slate-900">{item.q}</div>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600 shrink-0">
                  {item.a.assistant_mode}
                </span>
              </div>

              {/* 1. Direct Answer */}
              <div className={`p-3.5 rounded-lg border text-sm ${
                item.a.sufficient_evidence ? 'bg-cyan-50/60 border-cyan-200 text-slate-900' : 'bg-amber-50 border-amber-200 text-amber-900'
              }`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">1. Direct Answer</div>
                {item.a.direct_answer}
              </div>

              {/* 2. Payer Comparison */}
              {item.a.payer_comparison.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-2">2. Relevant Payer Comparison</div>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {item.a.payer_comparison.map((p, pi) => (
                      <div key={pi} className="p-3 rounded-lg border border-slate-200 bg-slate-50/60 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">{p.payer_name}</span>
                          <Link to={`/policies/${p.document_id}`} className="text-cyan-700 hover:underline">Open</Link>
                        </div>
                        <CoverageBadge value={p.coverage_decision} />
                        <div className="text-slate-600">Prior Auth: {p.prior_authorization_required || 'Not specified'}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 3. Explanation */}
              <div className="text-xs text-slate-700">
                <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-1">3. Explanation (AI Interpretation)</div>
                <p>{item.a.explanation}</p>
              </div>

              {/* 4-7. Exact Evidence & Citations */}
              {item.a.exact_evidence.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 mb-2">4–7. Exact Evidence, Document, Page &amp; Section</div>
                  <div className="space-y-2">
                    {item.a.exact_evidence.map((ev, ei) => {
                      const cit = item.a.citations[ei]
                      return (
                        <div key={ei} className="p-3 rounded-lg border border-slate-200 text-xs bg-white">
                          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                            <span className="font-semibold text-slate-800">
                              {ev.payer_name} &middot; <span className="font-mono text-cyan-800">{ev.field_name}</span>
                            </span>
                            <div className="flex items-center gap-2 text-[11px] text-slate-500">
                              {cit && (
                                <Link to={`/policies/${cit.document_id}`} className="text-cyan-700 hover:underline">
                                  {cit.policy_title} (p.{ev.page_number || '?'}, {ev.section_heading || 'Section'})
                                </Link>
                              )}
                              {ev.is_verified_in_source && (
                                <span className="inline-flex items-center gap-0.5 text-emerald-700 font-medium">
                                  <ShieldCheck className="w-3 h-3" /> Verified
                                </span>
                              )}
                            </div>
                          </div>
                          <p className="text-slate-600 italic">"{ev.exact_text}"</p>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}

              {/* 8. Confidence & Review Status */}
              <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-4 text-xs text-slate-600">
                <span><strong>Confidence:</strong> <span className="tabular-nums">{formatPct(item.a.confidence)}</span></span>
                <span className="flex items-center gap-1.5"><strong>Review Status:</strong> <ReviewStatusBadge value={item.a.review_status} /></span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
