import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { GitCompare, RefreshCw } from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { VariationItem } from '../types/api'
import { EmptyState, PageHeader, ReviewStatusBadge } from '../components/UI'

export function ConflictsPage() {
  const [items, setItems] = useState<VariationItem[]>([])
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    api.get<VariationItem[]>('/api/variations').then(setItems).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const runDetection = async () => {
    await api.post('/api/intelligence/run')
    load()
  }

  const updateStatus = async (id: number, status: string) => {
    await api.post(`/api/variations/${id}/review`, { human_review_status: status, reviewer: 'local_analyst' })
    load()
  }

  return (
    <div>
      <PageHeader
        title="Conflict & Variation Detection"
        subtitle="Meaningful rule differences detected across payer policies — backed by source evidence excerpts."
        actions={
          <button
            onClick={runDetection}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
          >
            <RefreshCw className="w-4 h-4" /> Re-run Detection
          </button>
        }
      />

      {loading ? (
        <div className="p-6 text-sm text-slate-500">Loading variations...</div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<GitCompare className="w-5 h-5" />}
          title="No policy variations detected yet"
          description="Ingest policies from two or more payers covering the same medical service to detect coverage, PA, frequency, or modifier conflicts."
        />
      ) : (
        <div className="space-y-4">
          {items.map((v) => (
            <div key={v.id} className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-800 border border-indigo-200 text-xs font-medium">
                      {v.difference_category}
                    </span>
                    <span className={`px-2 py-0.5 rounded text-xs font-medium capitalize ${
                      v.operational_significance === 'high' ? 'bg-rose-50 text-rose-700 border border-rose-200'
                      : 'bg-amber-50 text-amber-800 border border-amber-200'
                    }`}>
                      {v.operational_significance} significance
                    </span>
                    {v.is_medicare_divergence && (
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-xs font-medium">
                        Includes Medicare baseline
                      </span>
                    )}
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900">{v.title}</h3>
                  <p className="text-xs text-slate-600 mt-1">{v.description}</p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <ReviewStatusBadge value={v.human_review_status} />
                  <span className="text-[11px] text-slate-500 tabular-nums">Conf: {formatPct(v.confidence)}</span>
                </div>
              </div>

              {v.evidence_refs.length > 0 && (
                <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {v.evidence_refs.map((ref, idx) => (
                    <div key={idx} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-semibold text-slate-800">{ref.payer_name}</span>
                        {ref.document_id && (
                          <Link to={`/policies/${ref.document_id}`} className="text-cyan-700 hover:underline">
                            p.{ref.page_number || '?'} &rarr;
                          </Link>
                        )}
                      </div>
                      <p className="text-slate-600 italic">
                        {ref.exact_text ? `"${ref.exact_text}"` : 'Open document to inspect supporting text.'}
                      </p>
                    </div>
                  ))}
                </div>
              )}

              <div className="mt-3 pt-3 border-t border-slate-100 flex items-center gap-2">
                <button onClick={() => updateStatus(v.id, 'approved')} className="px-2.5 py-1 rounded bg-emerald-600 text-white text-xs font-medium">
                  Confirm Variation
                </button>
                <button onClick={() => updateStatus(v.id, 'dismissed')} className="px-2.5 py-1 rounded border border-slate-200 text-slate-700 text-xs font-medium hover:bg-slate-50">
                  Dismiss (Wording Only)
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
