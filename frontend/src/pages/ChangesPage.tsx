import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, History } from 'lucide-react'
import { api, formatDateTime } from '../lib/api'
import type { PolicyChange } from '../types/api'
import { EmptyState, PageHeader } from '../components/UI'

export function ChangesPage() {
  const [changes, setChanges] = useState<PolicyChange[]>([])

  useEffect(() => {
    api.get<PolicyChange[]>('/api/changes').then(setChanges)
  }, [])

  return (
    <div>
      <PageHeader
        title="Policy Change Tracker"
        subtitle="Immutable version history and rule-level diffs detected whenever a revised policy document is ingested."
      />

      {changes.length === 0 ? (
        <EmptyState
          icon={<History className="w-5 h-5" />}
          title="No policy version changes recorded yet"
          description="Upload a revised PDF using the same Payer and Policy ID as an existing policy to generate automatic version diffs."
        />
      ) : (
        <div className="space-y-4">
          {changes.map((c) => (
            <div key={c.id} className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="px-2 py-0.5 rounded bg-cyan-50 text-cyan-800 border border-cyan-200 text-xs font-medium">
                    {c.change_category}
                  </span>
                  <span className="text-sm font-semibold text-slate-900">{c.document_title}</span>
                  <span className="text-xs text-slate-500">({c.payer_name})</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <span className="font-mono bg-slate-100 px-2 py-0.5 rounded">
                    {c.from_version} &rarr; {c.to_version}
                  </span>
                  {c.document_id && (
                    <Link to={`/policies/${c.document_id}`} className="text-cyan-700 hover:underline font-medium">
                      View Policy
                    </Link>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-rose-50/50 border border-rose-100">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-rose-700 mb-1">Previous Rule ({c.field_name})</div>
                  <div className="text-slate-800">{c.previous_rule || 'Not specified'}</div>
                  {c.old_evidence && <p className="text-[11px] text-slate-500 italic mt-1.5">"{c.old_evidence}"</p>}
                </div>
                <div className="p-3 rounded-lg bg-emerald-50/50 border border-emerald-100">
                  <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide text-emerald-700 mb-1">
                    <ArrowRight className="w-3 h-3" /> Updated Rule ({c.field_name})
                  </div>
                  <div className="text-slate-800">{c.updated_rule || 'Not specified'}</div>
                  {c.new_evidence && <p className="text-[11px] text-slate-500 italic mt-1.5">"{c.new_evidence}"</p>}
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                <span><strong>Potential operational impact:</strong> {c.potential_impact || 'Review impacted workflow.'}</span>
                <span>Effective: {c.effective_date || '—'} &middot; Logged {formatDateTime(c.created_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
