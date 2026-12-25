import React from 'react'
import { AlertTriangle, CheckCircle2, Clock, FileQuestion, Info, ShieldAlert, XCircle } from 'lucide-react'

export function CoverageBadge({ value }: { value: string }) {
  const styles: Record<string, string> = {
    Covered: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    'Conditionally Covered': 'bg-blue-50 text-blue-700 border-blue-200',
    'Not Covered': 'bg-rose-50 text-rose-700 border-rose-200',
    'Not Addressed': 'bg-slate-100 text-slate-600 border-slate-200',
    'Unable to Determine': 'bg-amber-50 text-amber-800 border-amber-200',
  }
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${styles[value] || styles['Unable to Determine']}`}>
      {value}
    </span>
  )
}

export function SeverityBadge({ value }: { value: string }) {
  const map: Record<string, { cls: string; icon: React.ReactNode }> = {
    Critical: { cls: 'bg-rose-50 text-rose-700 border-rose-200', icon: <XCircle className="w-3 h-3" /> },
    High: { cls: 'bg-orange-50 text-orange-700 border-orange-200', icon: <ShieldAlert className="w-3 h-3" /> },
    Medium: { cls: 'bg-amber-50 text-amber-800 border-amber-200', icon: <AlertTriangle className="w-3 h-3" /> },
    Low: { cls: 'bg-blue-50 text-blue-700 border-blue-200', icon: <Clock className="w-3 h-3" /> },
    Informational: { cls: 'bg-slate-100 text-slate-700 border-slate-200', icon: <FileQuestion className="w-3 h-3" /> },
  }
  const st = map[value] || map.Informational
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium border ${st.cls}`}>
      {st.icon}
      {value}
    </span>
  )
}

export function ReviewStatusBadge({ value }: { value: string }) {
  const styles: Record<string, string> = {
    approved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    processed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    pending_review: 'bg-blue-50 text-blue-700 border-blue-200',
    review_pending: 'bg-blue-50 text-blue-700 border-blue-200',
    suggested: 'bg-blue-50 text-blue-700 border-blue-200',
    needs_correction: 'bg-amber-50 text-amber-800 border-amber-200',
    needs_follow_up: 'bg-amber-50 text-amber-800 border-amber-200',
    rejected: 'bg-rose-50 text-rose-700 border-rose-200',
    dismissed: 'bg-slate-100 text-slate-600 border-slate-200',
  }
  const label = value.replace(/_/g, ' ')
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium border capitalize ${styles[value] || 'bg-slate-100 text-slate-700 border-slate-200'}`}>
      {(value === 'approved' || value === 'processed') && <CheckCircle2 className="w-3 h-3" />}
      {label}
    </span>
  )
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="bg-white border border-dashed border-blue-200 rounded-2xl p-10 text-center flex flex-col items-center justify-center gap-3 shadow-2xs">
      <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center">{icon}</div>
      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <p className="text-sm text-slate-500 max-w-md">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string
  subtitle: string
  actions?: React.ReactNode
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">{title}</h1>
        <p className="text-sm text-slate-500 mt-1">{subtitle}</p>
      </div>
      {actions && <div className="flex items-center gap-2.5 flex-wrap">{actions}</div>}
    </div>
  )
}

export function DisclaimerBanner({ text }: { text: string }) {
  return (
    <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs text-blue-900">
      <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
      <p>{text}</p>
    </div>
  )
}
