import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Bot,
  Building2,
  CheckCircle2,
  ClipboardList,
  Columns3,
  FileText,
  GitCompare,
  ShieldAlert,
  UploadCloud,
} from 'lucide-react'
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, formatBytes, formatDateTime } from '../lib/api'
import type { DashboardSummary } from '../types/api'
import { PageHeader, ReviewStatusBadge } from '../components/UI'

// Clean Blue + Green chart palette
const PIE_COLORS = ['#2563eb', '#16a34a', '#0ea5e9', '#64748b', '#ef4444']
const SEV_COLORS: Record<string, string> = {
  Critical: '#dc2626',
  High: '#2563eb',
  Medium: '#0ea5e9',
  Low: '#16a34a',
  Informational: '#64748b',
}

export function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<DashboardSummary>('/api/dashboard/summary').then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) {
    return <div className="p-6 bg-rose-50 border border-rose-200 rounded-2xl text-sm text-rose-800">{error}</div>
  }
  if (!data) {
    return <div className="text-sm text-slate-500 p-6">Loading your workspace...</div>
  }

  const c = data.counts
  const kpis = [
    { label: 'Payers', value: c.registered_payers, icon: Building2, accent: 'text-blue-600 bg-blue-50' },
    { label: 'Documents', value: c.ingested_documents, icon: FileText, accent: 'text-blue-600 bg-blue-50' },
    { label: 'Processed', value: c.processed_policies, icon: CheckCircle2, accent: 'text-emerald-600 bg-emerald-50' },
    { label: 'Need Review', value: c.pending_human_reviews, icon: ClipboardList, accent: 'text-blue-700 bg-blue-50' },
    { label: 'Conflicts', value: c.detected_variations, icon: GitCompare, accent: 'text-emerald-700 bg-emerald-50' },
    { label: 'Risk Flags', value: c.payment_integrity_risk_indicators, icon: ShieldAlert, accent: 'text-emerald-700 bg-emerald-50' },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Welcome to Payer Intelligence"
        subtitle="Upload payer policies, review extracted rules, and compare coverage side by side."
        actions={
          <div className="flex items-center gap-2.5">
            <Link
              to="/assistant"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white border border-blue-200 text-blue-700 text-sm font-medium hover:bg-blue-50 transition-colors"
            >
              <Bot className="w-4 h-4" />
              Ask AI Assistant
            </Link>
            <Link
              to="/ingest"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 transition-colors shadow-xs"
            >
              <UploadCloud className="w-4 h-4" />
              Upload Policy PDF
            </Link>
          </div>
        }
      />

      {/* Friendly 3-Step Workflow Guide */}
      <div className="bg-gradient-to-r from-blue-600 to-emerald-600 rounded-2xl p-5 text-white shadow-sm">
        <div className="text-xs font-semibold uppercase tracking-wider text-blue-100 mb-3">
          Simple 3-Step Workflow
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Link to="/ingest" className="bg-white/15 hover:bg-white/20 transition-colors rounded-xl p-3.5 flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold">1. Upload a Policy</div>
              <div className="text-xs text-blue-50 mt-0.5">Add a PDF or public URL</div>
            </div>
            <ArrowRight className="w-4 h-4 shrink-0" />
          </Link>
          <Link to="/policies" className="bg-white/15 hover:bg-white/20 transition-colors rounded-xl p-3.5 flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold">2. Verify Evidence</div>
              <div className="text-xs text-blue-50 mt-0.5">Check extracted rules &amp; pages</div>
            </div>
            <ArrowRight className="w-4 h-4 shrink-0" />
          </Link>
          <Link to="/comparison" className="bg-white/15 hover:bg-white/20 transition-colors rounded-xl p-3.5 flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold">3. Compare Payers</div>
              <div className="text-xs text-blue-50 mt-0.5">Spot conflicts &amp; risk flags</div>
            </div>
            <Columns3 className="w-4 h-4 shrink-0" />
          </Link>
        </div>
      </div>

      {/* Clean KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map((k) => {
          const Icon = k.icon
          return (
            <div key={k.label} className="bg-white border border-blue-100 rounded-2xl p-4 shadow-2xs">
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-medium text-slate-500">{k.label}</span>
                <div className={`w-8 h-8 rounded-xl flex items-center justify-center ${k.accent}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <div className="text-2xl font-bold text-slate-900 tabular-nums">{k.value}</div>
            </div>
          )
        })}
      </div>

      {/* Validation Status Pill */}
      <div className="bg-white border border-blue-100 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-slate-700">Validation Status:</span>
          <span className="px-2.5 py-0.5 rounded-full font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
            {data.validation_status}
          </span>
        </div>
        <span className="text-slate-500">{data.data_integrity_note}</span>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-blue-100 rounded-2xl p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-slate-900 mb-4">Coverage Decisions</h2>
          {data.coverage_distribution.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-xs text-slate-400">
              Upload a policy PDF to see coverage breakdown.
            </div>
          ) : (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.coverage_distribution}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={74}
                    innerRadius={44}
                    paddingAngle={3}
                  >
                    {data.coverage_distribution.map((entry, idx) => (
                      <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
          <div className="flex flex-wrap gap-3 mt-2">
            {data.coverage_distribution.map((item, idx) => (
              <div key={item.name} className="flex items-center gap-1.5 text-xs text-slate-600">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }} />
                <span>{item.name}</span>
                <span className="font-semibold tabular-nums text-slate-900">({item.value})</span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-blue-100 rounded-2xl p-5 shadow-2xs">
          <h2 className="text-sm font-semibold text-slate-900 mb-4">Risk Indicators by Severity</h2>
          {data.risk_severity_distribution.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-xs text-slate-400">
              No risk indicators detected yet.
            </div>
          ) : (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.risk_severity_distribution}>
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="value" radius={[8, 8, 0, 0]}>
                    {data.risk_severity_distribution.map((entry) => (
                      <Cell key={entry.name} fill={SEV_COLORS[entry.name] || '#2563eb'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          <p className="text-[11px] text-slate-500 mt-2">
            Policy-based indicators only — never asserts claim overpayments.
          </p>
        </div>
      </div>

      {/* Recent Lists */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="bg-white border border-blue-100 rounded-2xl overflow-hidden shadow-2xs">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Policies</h2>
            <Link to="/policies" className="text-xs font-medium text-blue-600 hover:underline">
              View all
            </Link>
          </div>
          {data.recent_updates.length === 0 ? (
            <div className="p-6 text-xs text-slate-400 text-center">No policies uploaded yet.</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.recent_updates.map((u) => (
                <Link
                  key={u.document_id}
                  to={`/policies/${u.document_id}`}
                  className="px-5 py-3.5 flex items-center justify-between gap-3 hover:bg-blue-50/40 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-900 truncate flex items-center gap-2">
                      <span>{u.title}</span>
                      {u.is_sample && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-md bg-blue-50 text-blue-700 border border-blue-200 font-semibold">
                          SAMPLE
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {u.payer_name} &middot; v{u.version_number}
                    </div>
                  </div>
                  <ReviewStatusBadge value={u.status} />
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white border border-blue-100 rounded-2xl overflow-hidden shadow-2xs">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent Uploads &amp; Fetches</h2>
            <Link to="/ingest" className="text-xs font-medium text-blue-600 hover:underline">
              Upload more
            </Link>
          </div>
          {data.recent_ingestion_logs.length === 0 ? (
            <div className="p-6 text-xs text-slate-400 text-center">No activity yet.</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.recent_ingestion_logs.map((l) => (
                <div key={l.id} className="px-5 py-3.5 flex items-center justify-between gap-3 text-xs">
                  <div className="min-w-0">
                    <div className="font-medium text-slate-800 truncate">{l.target}</div>
                    <div className="text-slate-500 mt-0.5">
                      {formatBytes(l.bytes_processed)} &middot; {formatDateTime(l.created_at)}
                    </div>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                      l.status === 'success'
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : l.status === 'duplicate'
                        ? 'bg-blue-50 text-blue-700 border-blue-200'
                        : 'bg-rose-50 text-rose-700 border-rose-200'
                    }`}
                  >
                    {l.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
