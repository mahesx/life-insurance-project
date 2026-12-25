import { useEffect, useState } from 'react'
import { AlertTriangle, RefreshCw, ShieldAlert } from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { RiskItem } from '../types/api'
import { DisclaimerBanner, EmptyState, PageHeader, ReviewStatusBadge, SeverityBadge } from '../components/UI'

export function RisksPage({ mode = 'payment_integrity' }: { mode?: 'payment_integrity' | 'ambiguity' }) {
  const [items, setItems] = useState<RiskItem[]>([])
  const [severity, setSeverity] = useState('')
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    const params = new URLSearchParams({ finding_type: mode })
    if (severity) params.set('severity', severity)
    api.get<RiskItem[]>(`/api/risks?${params.toString()}`).then(setItems).finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, severity])

  const rerun = async () => {
    await api.post('/api/intelligence/run')
    load()
  }

  const updateStatus = async (id: number, status: string) => {
    await api.post(`/api/risks/${id}/review`, { human_review_status: status, reviewer: 'local_analyst' })
    load()
  }

  const isRisk = mode === 'payment_integrity'

  return (
    <div>
      <PageHeader
        title={isRisk ? 'Payment Integrity Risk Indicators' : 'Policy Ambiguity Review'}
        subtitle={
          isRisk
            ? 'Policy-based potential risk indicators for modifier, bundling, billing, and Medicare divergence review.'
            : 'Vague clinical criteria, missing effective dates, and ambiguous coverage conditions requiring human review.'
        }
        actions={
          <div className="flex items-center gap-2">
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
            >
              <option value="">All Severities</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
              <option value="Informational">Informational</option>
            </select>
            <button
              onClick={rerun}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
            >
              <RefreshCw className="w-4 h-4" /> Scan Policies
            </button>
          </div>
        }
      />

      {isRisk ? (
        <DisclaimerBanner text="Important: Without claim-level data, all findings below are strictly potential payment integrity risk indicators based on published policy rules. They do not assert that any actual overpayment or improper claim occurred." />
      ) : (
        <DisclaimerBanner text="Not every missing field proves policy ambiguity. Review highlighted clauses in full document context before classifying a policy as incomplete or contradictory." />
      )}

      {loading ? (
        <div className="p-6 text-sm text-slate-500">Loading findings...</div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={isRisk ? <ShieldAlert className="w-5 h-5" /> : <AlertTriangle className="w-5 h-5" />}
          title={isRisk ? 'No risk indicators found' : 'No ambiguity findings flagged'}
          description="Ingest payer policies and click Scan Policies to analyze modifier rules, bundling statements, and ambiguous language."
        />
      ) : (
        <div className="space-y-4">
          {items.map((r) => (
            <div key={r.id} className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <SeverityBadge value={r.severity} />
                    <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                      {r.risk_category}
                    </span>
                    {r.payer_name && <span className="text-xs text-slate-500">{r.payer_name}</span>}
                    {r.service_name && <span className="text-xs text-slate-400">&middot; {r.service_name}</span>}
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900">{r.title}</h3>
                  <p className="text-xs text-slate-600">{r.description}</p>
                </div>
                <div className="flex flex-col items-end gap-1.5">
                  <ReviewStatusBadge value={r.human_review_status} />
                  <span className="text-[11px] text-slate-500 tabular-nums">Conf: {formatPct(r.confidence)}</span>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="font-semibold text-slate-800 mb-1">Potential Impact</div>
                  <p className="text-slate-600">{r.potential_impact}</p>
                </div>
                <div className="p-3 rounded-lg bg-cyan-50/50 border border-cyan-100">
                  <div className="font-semibold text-cyan-900 mb-1">Recommended Review Action</div>
                  <p className="text-cyan-800">{r.recommended_review_action}</p>
                </div>
              </div>

              {r.exact_evidence.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Exact Source Evidence</div>
                  {r.exact_evidence.map((ev, i) => (
                    <div key={i} className="p-2.5 rounded border border-slate-200 bg-white text-xs text-slate-700">
                      <span className="font-mono text-[11px] text-cyan-800 mr-2">
                        p.{ev.page_number || '?'} &middot; {ev.section_heading || 'Section'}
                      </span>
                      <span className="italic">"{ev.exact_text}"</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="mt-3 pt-3 border-t border-slate-100 flex items-center gap-2">
                <button onClick={() => updateStatus(r.id, 'approved')} className="px-2.5 py-1 rounded bg-emerald-600 text-white text-xs font-medium">
                  Confirm Finding
                </button>
                <button onClick={() => updateStatus(r.id, 'needs_follow_up')} className="px-2.5 py-1 rounded bg-amber-100 text-amber-900 text-xs font-medium">
                  Needs Follow-up
                </button>
                <button onClick={() => updateStatus(r.id, 'dismissed')} className="px-2.5 py-1 rounded border border-slate-200 text-slate-600 text-xs font-medium">
                  Dismiss
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
