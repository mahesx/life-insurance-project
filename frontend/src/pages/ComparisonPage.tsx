import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Columns3, Download } from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { NormalizedService } from '../types/api'
import { CoverageBadge, DisclaimerBanner, EmptyState, PageHeader, ReviewStatusBadge } from '../components/UI'

interface ComparisonResponse {
  service: { id: number; code: string; canonical_name: string; category: string }
  policies: {
    extraction_id: number
    document_id: number
    payer_name: string
    payer_type: string
    version_label: string
    policy_id: string | null
    coverage_decision: string
    human_review_status: string
    match_confidence: number
    is_sample: boolean
  }[]
  matrix: {
    field: string
    label: string
    has_difference: boolean
    values: Record<string, string | string[] | null>
  }[]
  difference_count: number
  similarity_indicator: number | null
  medicare_benchmark_note: string
}

export function ComparisonPage() {
  const [services, setServices] = useState<NormalizedService[]>([])
  const [serviceId, setServiceId] = useState<string>('')
  const [data, setData] = useState<ComparisonResponse | null>(null)

  useEffect(() => {
    api.get<NormalizedService[]>('/api/services').then((svcs) => {
      setServices(svcs)
      const withMaps = svcs.find((s) => s.mapped_policy_count > 0) || svcs[0]
      if (withMaps) setServiceId(String(withMaps.id))
    })
  }, [])

  useEffect(() => {
    if (!serviceId) return
    api.get<ComparisonResponse>(`/api/comparison/${serviceId}`).then(setData)
  }, [serviceId])

  const renderValue = (field: string, val: string | string[] | null) => {
    if (val === null || val === undefined || (Array.isArray(val) && val.length === 0)) {
      return <span className="text-slate-400 italic">Not specified</span>
    }
    if (field === 'coverage_decision' && typeof val === 'string') {
      return <CoverageBadge value={val} />
    }
    if (Array.isArray(val)) {
      return (
        <ul className="space-y-1 list-disc list-inside text-xs text-slate-700">
          {val.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )
    }
    return <span className="text-xs text-slate-800">{val}</span>
  }

  return (
    <div>
      <PageHeader
        title="Multi-Payer Comparison"
        subtitle="Side-by-side policy comparison across normalized medical services with difference highlighting."
        actions={
          <>
            <select
              value={serviceId}
              onChange={(e) => setServiceId(e.target.value)}
              className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
            >
              {services.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.canonical_name} ({s.mapped_policy_count})
                </option>
              ))}
            </select>
            {serviceId && (
              <a
                href={`/api/reports/export/comparison?service_id=${serviceId}`}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700"
              >
                <Download className="w-4 h-4" /> Export CSV
              </a>
            )}
          </>
        }
      />

      {data && <DisclaimerBanner text={data.medicare_benchmark_note} />}

      {!data || data.policies.length === 0 ? (
        <EmptyState
          icon={<Columns3 className="w-5 h-5" />}
          title="No policies mapped to this service yet"
          description="Ingest two or more public payer policies for the same medical topic (e.g., Sleep Studies) to unlock side-by-side comparison."
          action={
            <Link to="/ingest" className="px-4 py-2 rounded-lg bg-[#0e7490] text-white text-sm font-medium">
              Ingest Policies
            </Link>
          }
        />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-3 text-xs">
            <span className="px-3 py-1 rounded-full bg-white border border-slate-200 text-slate-700">
              Policies compared: <strong className="tabular-nums">{data.policies.length}</strong>
            </span>
            <span className="px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800">
              Attributes differing: <strong className="tabular-nums">{data.difference_count}</strong>
            </span>
            <span className="px-3 py-1 rounded-full bg-cyan-50 border border-cyan-200 text-cyan-800">
              Similarity indicator: <strong className="tabular-nums">{formatPct(data.similarity_indicator)}</strong>
            </span>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200">
                  <th className="px-4 py-3 text-xs font-semibold text-slate-600 w-48 align-top">Attribute</th>
                  {data.policies.map((p) => (
                    <th key={p.extraction_id} className="px-4 py-3 text-xs align-top min-w-[240px] border-l border-slate-200">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="font-semibold text-slate-900">{p.payer_name}</span>
                        {p.payer_type === 'medicare' && (
                          <span className="px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-800 text-[10px] font-semibold">
                            BASELINE
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5 font-mono">{p.policy_id || 'No ID'} &middot; {p.version_label}</div>
                      <div className="mt-1.5 flex items-center gap-2">
                        <ReviewStatusBadge value={p.human_review_status} />
                        <Link to={`/policies/${p.document_id}`} className="text-[11px] text-cyan-700 hover:underline font-medium">
                          Evidence
                        </Link>
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {data.matrix.map((row) => (
                  <tr key={row.field} className={row.has_difference ? 'bg-amber-50/40' : ''}>
                    <td className="px-4 py-3 text-xs font-semibold text-slate-800 align-top">
                      <div>{row.label}</div>
                      {row.has_difference && (
                        <span className="inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-medium">
                          DIFFERENCE
                        </span>
                      )}
                    </td>
                    {data.policies.map((p) => (
                      <td key={p.extraction_id} className="px-4 py-3 align-top border-l border-slate-200">
                        {renderValue(row.field, row.values[String(p.extraction_id)] ?? null)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
