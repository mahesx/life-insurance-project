import { Download, FileText } from 'lucide-react'
import { PageHeader } from '../components/UI'

const REPORTS = [
  { key: 'policies', title: 'Policy Catalog & Extractions Report', desc: 'All current ingested policies, coverage decisions, prior auth requirements, effective dates, and review statuses.' },
  { key: 'comparison', title: 'Multi-Payer Comparison Matrix', desc: 'Side-by-side comparison CSV across payers for the primary mapped medical service.' },
  { key: 'variations', title: 'Policy Conflicts & Variations Report', desc: 'Detected cross-payer differences including Medicare baseline divergences.' },
  { key: 'risks', title: 'Payment Integrity Risk Indicators Report', desc: 'Rule-based policy risk indicators with severity, recommended actions, and required non-claim disclaimer.' },
  { key: 'changes', title: 'Policy Change History Report', desc: 'Version-to-version rule diffs, effective dates, and operational impacts.' },
  { key: 'validation', title: 'Validation Ground-Truth Report', desc: 'All human-labelled validation records comparing AI output against verified ground truth.' },
]

export function ReportsPage() {
  return (
    <div>
      <PageHeader
        title="Reports & Exports"
        subtitle="Export live database records to CSV for downstream analytics, audits, and stakeholder reviews."
      />
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {REPORTS.map((r) => (
          <div key={r.key} className="bg-white border border-blue-100 rounded-2xl p-5 flex flex-col justify-between gap-4 shadow-2xs">
            <div>
              <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center mb-3">
                <FileText className="w-4 h-4" />
              </div>
              <h3 className="text-sm font-semibold text-slate-900">{r.title}</h3>
              <p className="text-xs text-slate-500 mt-1">{r.desc}</p>
            </div>
            <a
              href={`/api/reports/export/${r.key}`}
              className="inline-flex items-center justify-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </a>
          </div>
        ))}
      </div>
    </div>
  )
}
