import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Landmark } from 'lucide-react'
import { api } from '../lib/api'
import { CoverageBadge, DisclaimerBanner, EmptyState, PageHeader } from '../components/UI'

interface BenchmarkEntry {
  service: { id: number; code: string; canonical_name: string; category: string }
  has_medicare_baseline: boolean
  difference_count: number
  medicare_policies: { document_id: number; payer_name: string; policy_id: string | null; coverage_decision: string; prior_authorization_required: string | null }[]
  commercial_policies: { document_id: number; payer_name: string; policy_id: string | null; coverage_decision: string; prior_authorization_required: string | null }[]
}

export function MedicarePage() {
  const [data, setData] = useState<{ disclaimer: string; benchmarks: BenchmarkEntry[] } | null>(null)

  useEffect(() => {
    api.get<{ disclaimer: string; benchmarks: BenchmarkEntry[] }>('/api/medicare/benchmark').then(setData)
  }, [])

  return (
    <div>
      <PageHeader
        title="Medicare Benchmarking"
        subtitle="Compare commercial payer medical policies against CMS Medicare NCD/LCD reference baselines."
      />

      <DisclaimerBanner text={data?.disclaimer || 'Medicare NCD/LCD rules are presented strictly as a comparison benchmark, not a universal commercial coverage rule.'} />

      {!data || data.benchmarks.length === 0 ? (
        <EmptyState
          icon={<Landmark className="w-5 h-5" />}
          title="No Medicare benchmark comparisons available yet"
          description="Ingest a CMS Medicare NCD/LCD document alongside commercial payer policies for the same service."
          action={
            <Link to="/ingest" className="px-4 py-2 rounded-lg bg-[#0e7490] text-white text-sm font-medium">
              Ingest Medicare Policy
            </Link>
          }
        />
      ) : (
        <div className="space-y-5">
          {data.benchmarks.map((b) => (
            <div key={b.service.id} className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">{b.service.canonical_name}</h2>
                  <p className="text-xs text-slate-500">{b.service.category} &middot; {b.difference_count} attribute difference(s)</p>
                </div>
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                  b.has_medicare_baseline ? 'bg-indigo-50 text-indigo-800 border-indigo-200' : 'bg-amber-50 text-amber-800 border-amber-200'
                }`}>
                  {b.has_medicare_baseline ? 'Medicare Baseline Linked' : 'Baseline Pending'}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-slate-200">
                <div className="p-4">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-indigo-700 mb-2.5">Medicare Baseline (CMS)</div>
                  {b.medicare_policies.length === 0 ? (
                    <div className="text-xs text-slate-400 italic">No CMS NCD/LCD document ingested for this service yet.</div>
                  ) : (
                    b.medicare_policies.map((p) => (
                      <div key={p.document_id} className="p-3 rounded-lg bg-indigo-50/50 border border-indigo-100 text-xs space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-slate-900">{p.payer_name}</span>
                          <Link to={`/policies/${p.document_id}`} className="text-cyan-700 hover:underline">Evidence</Link>
                        </div>
                        <div className="font-mono text-[11px] text-slate-500">{p.policy_id || 'No ID'}</div>
                        <div className="flex items-center gap-2 pt-1">
                          <CoverageBadge value={p.coverage_decision} />
                          <span className="text-slate-600">PA: {p.prior_authorization_required || 'Not specified'}</span>
                        </div>
                      </div>
                    ))
                  )}
                </div>

                <div className="p-4 space-y-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Commercial Payers</div>
                  {b.commercial_policies.map((p) => (
                    <div key={p.document_id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900">{p.payer_name}</span>
                        <Link to={`/policies/${p.document_id}`} className="text-cyan-700 hover:underline">Evidence</Link>
                      </div>
                      <div className="font-mono text-[11px] text-slate-500">{p.policy_id || 'No ID'}</div>
                      <div className="flex items-center gap-2 pt-1">
                        <CoverageBadge value={p.coverage_decision} />
                        <span className="text-slate-600">PA: {p.prior_authorization_required || 'Not specified'}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
