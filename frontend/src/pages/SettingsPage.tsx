import React, { useEffect, useState } from 'react'
import { ExternalLink, Plus, Shield } from 'lucide-react'
import { api } from '../lib/api'
import type { HealthStatus, Payer, SourceRecord } from '../types/api'
import { PageHeader } from '../components/UI'

export function SettingsPage() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [payers, setPayers] = useState<Payer[]>([])
  const [sources, setSources] = useState<SourceRecord[]>([])
  const [newName, setNewName] = useState('')
  const [newUrl, setNewUrl] = useState('')
  const [newPayerId, setNewPayerId] = useState('')

  const load = () => {
    api.get<HealthStatus>('/api/health').then(setHealth)
    api.get<Payer[]>('/api/payers').then((ps) => {
      setPayers(ps)
      if (ps.length > 0 && !newPayerId) setNewPayerId(String(ps[0].id))
    })
    api.get<SourceRecord[]>('/api/sources').then(setSources)
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const addSource = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newName || !newUrl || !newPayerId) return
    await api.post('/api/sources', {
      payer_id: Number(newPayerId),
      name: newName,
      base_url: newUrl,
      source_type: newUrl.toLowerCase().endsWith('.pdf') ? 'pdf' : 'html',
      respect_robots_txt: true,
    })
    setNewName('')
    setNewUrl('')
    load()
  }

  return (
    <div>
      <PageHeader
        title="Settings & Source Management"
        subtitle="Inspect live system integrations, manage the public payer source registry, and review governance guardrails."
      />

      {health && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <div className="bg-white border border-slate-200 rounded-xl p-4 text-xs">
            <div className="text-[10px] font-semibold uppercase text-slate-400">Database Engine</div>
            <div className="text-sm font-semibold text-slate-900 mt-1">{health.database.dialect.toUpperCase()}</div>
            <div className="text-slate-500 mt-0.5">{health.database.mode}</div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4 text-xs">
            <div className="text-[10px] font-semibold uppercase text-slate-400">Active AI Extractor</div>
            <div className="text-sm font-semibold text-slate-900 mt-1">{health.llm_provider}</div>
            <div className="text-slate-500 mt-0.5">
              Gemini: {health.gemini_configured ? 'configured' : 'not set'} &middot; OpenAI: {health.openai_configured ? 'configured' : 'not set'}
            </div>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4 text-xs">
            <div className="text-[10px] font-semibold uppercase text-slate-400">OCR Engine (Tesseract)</div>
            <div className={`text-sm font-semibold mt-1 ${health.ocr.available ? 'text-emerald-700' : 'text-amber-700'}`}>
              {health.ocr.available ? 'Available' : 'Not Installed Locally'}
            </div>
            <div className="text-slate-500 mt-0.5">Docker image ships Tesseract pre-installed.</div>
          </div>
        </div>
      )}

      <div className="mb-6 bg-gradient-to-r from-blue-600 to-emerald-600 text-white rounded-2xl p-5 text-xs space-y-1.5 shadow-sm">
        <div className="flex items-center gap-2 font-semibold text-sm text-white">
          <Shield className="w-4 h-4 text-emerald-100" />
          Security, Compliance &amp; Intellectual Property Guardrails
        </div>
        <p className="text-blue-50">
          Publicly accessible policy URLs only. Respects <code className="font-mono">robots.txt</code> and per-domain rate limits; never bypasses authentication or scrapes login-protected portals. No PHI or real patient data is collected or required. Procedure code references store codes only — licensed CPT descriptions and proprietary InterQual/MCG criteria are never reproduced.
        </p>
      </div>

      {/* Add Source */}
      <form onSubmit={addSource} className="bg-white border border-slate-200 rounded-xl p-5 mb-6">
        <h2 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-1.5">
          <Plus className="w-4 h-4 text-cyan-700" /> Register New Public Policy Source
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <select value={newPayerId} onChange={(e) => setNewPayerId(e.target.value)} className="px-3 py-2 border border-slate-200 rounded-lg bg-white">
            {payers.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
          <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Source name" className="px-3 py-2 border border-slate-200 rounded-lg" required />
          <input type="url" value={newUrl} onChange={(e) => setNewUrl(e.target.value)} placeholder="https://..." className="px-3 py-2 border border-slate-200 rounded-lg" required />
          <button type="submit" className="px-4 py-2 rounded-xl bg-blue-600 text-white font-medium hover:bg-blue-700">
            Add Source
          </button>
        </div>
      </form>

      {/* Sources Registry Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Registered Public Sources ({sources.length})</h2>
        </div>
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
            <tr>
              <th className="px-4 py-2.5">Payer</th>
              <th className="px-4 py-2.5">Source Name</th>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">robots.txt</th>
              <th className="px-4 py-2.5">Last Status</th>
              <th className="px-4 py-2.5 text-right">URL</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sources.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3 font-medium text-slate-900">{s.payer_name}</td>
                <td className="px-4 py-3 text-slate-700">{s.name}</td>
                <td className="px-4 py-3 font-mono text-slate-500">{s.source_type}</td>
                <td className="px-4 py-3 text-emerald-700">{s.respect_robots_txt ? 'Enforced' : 'Off'}</td>
                <td className="px-4 py-3 text-slate-500">{s.last_status || 'not_yet_checked'}</td>
                <td className="px-4 py-3 text-right">
                  <a href={s.base_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-cyan-700 hover:underline">
                    Open <ExternalLink className="w-3 h-3" />
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
