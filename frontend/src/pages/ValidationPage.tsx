import React, { useEffect, useState } from 'react'
import { CheckSquare } from 'lucide-react'
import { api, formatPct } from '../lib/api'
import type { DocumentListItem, ValidationMetrics } from '../types/api'
import { DisclaimerBanner, PageHeader } from '../components/UI'

export function ValidationPage() {
  const [metrics, setMetrics] = useState<ValidationMetrics | null>(null)
  const [docs, setDocs] = useState<DocumentListItem[]>([])
  const [extractionId, setExtractionId] = useState('')
  const [fieldName, setFieldName] = useState('coverage_decision')
  const [gtValue, setGtValue] = useState('')
  const [isCorrect, setIsCorrect] = useState(true)
  const [citationOk, setCitationOk] = useState(true)
  const [reviewer, setReviewer] = useState('policy_analyst')
  const [notes, setNotes] = useState('')

  const load = () => {
    api.get<ValidationMetrics>('/api/validation/metrics').then(setMetrics)
    api.get<{ items: DocumentListItem[] }>('/api/documents?page_size=50').then((r) => {
      const withExt = r.items.filter((i) => i.extraction_id !== null)
      setDocs(withExt)
      if (withExt.length > 0 && !extractionId) setExtractionId(String(withExt[0].extraction_id))
    })
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const submitLabel = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!extractionId) return
    await api.post('/api/validation/records', {
      extraction_id: Number(extractionId),
      field_name: fieldName,
      ground_truth_value: gtValue || null,
      is_correct: isCorrect,
      citation_accurate: citationOk,
      reviewer_name: reviewer,
      notes: notes || null,
    })
    setGtValue('')
    setNotes('')
    load()
  }

  return (
    <div>
      <PageHeader
        title="Validation Center"
        subtitle="Transparent extraction accuracy computed strictly from human-labelled ground-truth records."
      />

      <DisclaimerBanner text="Payer Intelligence AI never fabricates accuracy percentages or reliability scores. Until human-labelled ground-truth records exist (target: 10–15 policies), status reads 'Not yet validated'." />

      {metrics && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4 mb-6">
          <div className="bg-white border border-slate-200 rounded-xl p-4 col-span-2 lg:col-span-1">
            <div className="text-[11px] font-medium text-slate-500 uppercase">Status</div>
            <div className="text-sm font-semibold text-slate-900 mt-1.5">{metrics.status}</div>
            <div className="text-[11px] text-slate-500 mt-1 tabular-nums">
              {metrics.validated_policies_count} / {metrics.recommended_min_policies} policies
            </div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="text-[11px] font-medium text-slate-500 uppercase">Precision</div>
            <div className="text-2xl font-semibold text-slate-900 mt-1 tabular-nums">{formatPct(metrics.extraction_precision)}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="text-[11px] font-medium text-slate-500 uppercase">Recall</div>
            <div className="text-2xl font-semibold text-slate-900 mt-1 tabular-nums">{formatPct(metrics.extraction_recall)}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="text-[11px] font-medium text-slate-500 uppercase">Field-Level F1</div>
            <div className="text-2xl font-semibold text-slate-900 mt-1 tabular-nums">{formatPct(metrics.field_level_f1)}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <div className="text-[11px] font-medium text-slate-500 uppercase">Citation Accuracy</div>
            <div className="text-2xl font-semibold text-slate-900 mt-1 tabular-nums">{formatPct(metrics.citation_accuracy)}</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={submitLabel} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3 text-xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <CheckSquare className="w-4 h-4 text-cyan-700" />
            Record Ground-Truth Evaluation
          </div>
          <div>
            <label className="block text-slate-600 font-medium mb-1">Extracted Policy</label>
            <select value={extractionId} onChange={(e) => setExtractionId(e.target.value)} className="w-full px-3 py-2 border border-slate-200 rounded-lg bg-white">
              {docs.length === 0 && <option value="">No extracted policies available</option>}
              {docs.map((d) => (
                <option key={d.id} value={d.extraction_id || ''}>
                  {d.payer_name} — {d.title}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-600 font-medium mb-1">Field Name</label>
              <select value={fieldName} onChange={(e) => setFieldName(e.target.value)} className="w-full px-3 py-2 border border-slate-200 rounded-lg bg-white">
                <option value="coverage_decision">coverage_decision</option>
                <option value="prior_authorization_required">prior_authorization_required</option>
                <option value="effective_date">effective_date</option>
                <option value="frequency_limitations">frequency_limitations</option>
                <option value="procedure_code_references">procedure_code_references</option>
                <option value="modifier_rules">modifier_rules</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">Reviewer Name</label>
              <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
          </div>
          <div>
            <label className="block text-slate-600 font-medium mb-1">Verified Ground-Truth Value</label>
            <input value={gtValue} onChange={(e) => setGtValue(e.target.value)} placeholder="e.g., Conditionally Covered" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
          </div>
          <div className="flex gap-5 pt-1">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={isCorrect} onChange={(e) => setIsCorrect(e.target.checked)} />
              AI extraction matches ground truth
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={citationOk} onChange={(e) => setCitationOk(e.target.checked)} />
              Citation &amp; page accurate
            </label>
          </div>
          <div>
            <label className="block text-slate-600 font-medium mb-1">Notes</label>
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Optional discrepancy details..." className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
          </div>
          <button
            type="submit"
            disabled={!extractionId}
            className="w-full py-2.5 rounded-xl bg-blue-600 text-white font-medium text-sm hover:bg-blue-700 disabled:opacity-50"
          >
            Save Ground-Truth Record &amp; Recompute Metrics
          </button>
        </form>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Field-Level Evaluation Metrics</h2>
          {!metrics || metrics.by_field.length === 0 ? (
            <div className="text-xs text-slate-500 p-6 text-center bg-slate-50 rounded-lg border border-dashed border-slate-200">
              {metrics?.note || 'Not yet validated.'}
            </div>
          ) : (
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
                <tr>
                  <th className="px-3 py-2">Field</th>
                  <th className="px-3 py-2">n</th>
                  <th className="px-3 py-2">Precision</th>
                  <th className="px-3 py-2">Recall</th>
                  <th className="px-3 py-2">F1</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {metrics.by_field.map((f) => (
                  <tr key={f.field_name}>
                    <td className="px-3 py-2 font-mono text-cyan-800">{f.field_name}</td>
                    <td className="px-3 py-2">{f.labelled_count}</td>
                    <td className="px-3 py-2">{formatPct(f.precision)}</td>
                    <td className="px-3 py-2">{formatPct(f.recall)}</td>
                    <td className="px-3 py-2 font-semibold">{formatPct(f.f1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}
