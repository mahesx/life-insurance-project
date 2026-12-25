import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, FileSearch, Search, UploadCloud } from 'lucide-react'
import { api } from '../lib/api'
import type { DocumentListItem, Payer } from '../types/api'
import { CoverageBadge, EmptyState, PageHeader, ReviewStatusBadge } from '../components/UI'

export function PoliciesPage() {
  const [items, setItems] = useState<DocumentListItem[]>([])
  const [payers, setPayers] = useState<Payer[]>([])
  const [q, setQ] = useState('')
  const [payerId, setPayerId] = useState('')
  const [coverage, setCoverage] = useState('')
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    const params = new URLSearchParams()
    if (q) params.set('q', q)
    if (payerId) params.set('payer_id', payerId)
    if (coverage) params.set('coverage_decision', coverage)
    api
      .get<{ items: DocumentListItem[] }>(`/api/documents?${params.toString()}`)
      .then((res) => setItems(res.items))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    api.get<Payer[]>('/api/payers').then(setPayers)
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div>
      <PageHeader
        title="Policy Explorer"
        subtitle="Search, filter, and inspect ingested public payer policy documents and structured extractions."
        actions={
          <Link
            to="/ingest"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
          >
            <UploadCloud className="w-4 h-4" />
            Upload Policy
          </Link>
        }
      />

      <div className="bg-white border border-slate-200 rounded-xl p-4 mb-5 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
            placeholder="Search by policy title, ID, or payer..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-cyan-500/30 focus:border-cyan-600"
          />
        </div>
        <select
          value={payerId}
          onChange={(e) => setPayerId(e.target.value)}
          className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
        >
          <option value="">All Payers</option>
          {payers.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select
          value={coverage}
          onChange={(e) => setCoverage(e.target.value)}
          className="px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white"
        >
          <option value="">All Coverage Decisions</option>
          <option value="Covered">Covered</option>
          <option value="Conditionally Covered">Conditionally Covered</option>
          <option value="Not Covered">Not Covered</option>
          <option value="Not Addressed">Not Addressed</option>
          <option value="Unable to Determine">Unable to Determine</option>
        </select>
        <button
          onClick={load}
          className="px-4 py-2 text-sm font-medium rounded-xl bg-blue-600 text-white hover:bg-blue-700"
        >
          Apply Filters
        </button>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500 p-6">Loading policies...</div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<FileSearch className="w-5 h-5" />}
          title="No policy documents found"
          description="Upload a public policy PDF or HTML file in the Ingestion Center to start extracting structured evidence."
          action={
            <Link to="/ingest" className="px-4 py-2 rounded-lg bg-[#0e7490] text-white text-sm font-medium">
              Go to Ingestion Center
            </Link>
          }
        />
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 font-semibold">Policy Document</th>
                <th className="px-4 py-3 font-semibold">Payer</th>
                <th className="px-4 py-3 font-semibold">Coverage</th>
                <th className="px-4 py-3 font-semibold">Prior Auth</th>
                <th className="px-4 py-3 font-semibold">Version / Effective</th>
                <th className="px-4 py-3 font-semibold">Review Status</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3.5 max-w-xs">
                    <Link to={`/policies/${item.id}`} className="font-medium text-slate-900 hover:text-cyan-700 block truncate">
                      {item.title}
                    </Link>
                    <div className="text-xs text-slate-500 mt-0.5 flex items-center gap-2">
                      <span className="font-mono">{item.policy_identifier || 'No Policy ID'}</span>
                      {item.is_sample && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-100 text-amber-800 font-medium">
                          SAMPLE
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="text-slate-800 font-medium">{item.payer_name}</div>
                    <div className="text-[11px] text-slate-500 capitalize">{item.payer_type}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <CoverageBadge value={item.coverage_decision} />
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-700">
                    {item.prior_authorization_required || 'Not specified'}
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-600 tabular-nums">
                    <div>v{item.current_version_number} ({item.page_count}p)</div>
                    <div>{item.effective_date || 'Date missing'}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <ReviewStatusBadge value={item.human_review_status} />
                  </td>
                  <td className="px-4 py-3.5 text-right whitespace-nowrap">
                    <Link
                      to={`/policies/${item.id}`}
                      className="text-xs font-medium text-cyan-700 hover:underline mr-3"
                    >
                      Inspect Evidence
                    </Link>
                    {item.source_url && (
                      <a
                        href={item.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center text-slate-400 hover:text-slate-700"
                        title="Original source URL"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
