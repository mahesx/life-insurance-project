import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Globe, UploadCloud } from 'lucide-react'
import { api, formatBytes, formatDateTime } from '../lib/api'
import type { IngestionLogItem, Payer } from '../types/api'
import { PageHeader } from '../components/UI'

export function IngestionPage() {
  const [payers, setPayers] = useState<Payer[]>([])
  const [logs, setLogs] = useState<IngestionLogItem[]>([])
  const [file, setFile] = useState<File | null>(null)
  const [payerId, setPayerId] = useState('')
  const [title, setTitle] = useState('')
  const [policyIdentifier, setPolicyIdentifier] = useState('')
  const [category, setCategory] = useState('Sleep Medicine')
  const [isSample, setIsSample] = useState(false)
  const [preferDeterministic, setPreferDeterministic] = useState(false)
  const [urlInput, setUrlInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ status: string; document_id?: number; message?: string; error?: string } | null>(null)

  const refreshLogs = () => {
    api.get<IngestionLogItem[]>('/api/logs?limit=30').then(setLogs)
  }

  useEffect(() => {
    api.get<Payer[]>('/api/payers').then((ps) => {
      setPayers(ps)
      if (ps.length > 0) setPayerId(String(ps[0].id))
    })
    refreshLogs()
  }, [])

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file || !payerId) return
    setBusy(true)
    setResult(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('payer_id', payerId)
      if (title) fd.append('title', title)
      if (policyIdentifier) fd.append('policy_identifier', policyIdentifier)
      if (category) fd.append('policy_category', category)
      fd.append('is_sample', String(isSample))
      fd.append('run_extraction', 'true')
      fd.append('prefer_deterministic', String(preferDeterministic))

      const res = await api.upload<Record<string, unknown>>('/api/documents/upload', fd)
      setResult({
        status: String(res.status),
        document_id: res.document_id as number | undefined,
        message:
          res.status === 'duplicate'
            ? String(res.message)
            : `Processed v${res.version_number} (${res.page_count} page(s), ${res.table_count} table(s), ${res.changes_detected || 0} change(s) detected).`,
      })
      setFile(null)
      refreshLogs()
    } catch (err) {
      setResult({ status: 'failed', error: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }

  const handleUrlIngest = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!urlInput || !payerId) return
    setBusy(true)
    setResult(null)
    try {
      const res = await api.post<Record<string, unknown>>('/api/documents/ingest-url', {
        url: urlInput,
        payer_id: Number(payerId),
        title: title || undefined,
        policy_identifier: policyIdentifier || undefined,
        policy_category: category || undefined,
        run_extraction: true,
        is_sample: false,
      })
      setResult({
        status: String(res.status),
        document_id: res.document_id as number | undefined,
        message: res.message ? String(res.message) : `URL fetch status: ${res.status}`,
        error: res.error ? String(res.error) : undefined,
      })
      refreshLogs()
    } catch (err) {
      setResult({ status: 'failed', error: (err as Error).message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <PageHeader
        title="Document Ingestion Center"
        subtitle="Upload public policy PDFs/HTML or trigger robots.txt-compliant URL fetches. Every upload runs parsing, structured extraction, citation grounding, normalization, and variation/risk checks."
      />

      {result && (
        <div
          className={`mb-5 p-4 rounded-xl border text-sm flex flex-wrap items-center justify-between gap-3 ${
            result.status === 'failed'
              ? 'bg-rose-50 border-rose-200 text-rose-800'
              : 'bg-emerald-50 border-emerald-200 text-emerald-900'
          }`}
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              <strong className="capitalize">{result.status}:</strong> {result.error || result.message}
            </span>
          </div>
          {result.document_id && (
            <Link
              to={`/policies/${result.document_id}`}
              className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white text-xs font-medium hover:bg-emerald-800"
            >
              Open Evidence Viewer &rarr;
            </Link>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 mb-6">
        {/* File Upload Card */}
        <form onSubmit={handleUpload} className="bg-white border border-blue-100 rounded-2xl p-5 space-y-4 shadow-2xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <UploadCloud className="w-4 h-4 text-blue-600" />
            Upload Policy PDF / HTML
          </div>

          <label className="block border-2 border-dashed border-blue-200 rounded-2xl p-6 text-center cursor-pointer hover:border-blue-500 hover:bg-blue-50/40 transition-colors">
            <input
              type="file"
              accept=".pdf,.html,.htm"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <div className="text-sm font-medium text-slate-800">
              {file ? file.name : 'Click to choose a public policy PDF or HTML file'}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {file ? formatBytes(file.size) : 'Max 25 MB &middot; Digital PDF, Scanned PDF (OCR when available), HTML'}
            </div>
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block text-slate-600 font-medium mb-1">Payer</label>
              <select value={payerId} onChange={(e) => setPayerId(e.target.value)} className="w-full px-3 py-2 border border-slate-200 rounded-lg bg-white">
                {payers.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">Policy ID (optional — enables v2 tracking)</label>
              <input value={policyIdentifier} onChange={(e) => setPolicyIdentifier(e.target.value)} placeholder="e.g., SYN-UHC-SLEEP-001" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">Title Override (optional)</label>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-detected from document" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
            <div>
              <label className="block text-slate-600 font-medium mb-1">Category</label>
              <input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Sleep Medicine" className="w-full px-3 py-2 border border-slate-200 rounded-lg" />
            </div>
          </div>

          <div className="flex flex-wrap gap-4 text-xs text-slate-600">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={isSample} onChange={(e) => setIsSample(e.target.checked)} />
              Label as synthetic sample document
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={preferDeterministic} onChange={(e) => setPreferDeterministic(e.target.checked)} />
              Force deterministic extractor (skip LLM API)
            </label>
          </div>

          <button
            type="submit"
            disabled={!file || busy}
            className="w-full py-2.5 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
          >
            {busy ? 'Processing & Extracting...' : 'Upload, Extract & Analyze Policy'}
          </button>
        </form>

        {/* Public URL Fetch Card */}
        <form onSubmit={handleUrlIngest} className="bg-white border border-blue-100 rounded-2xl p-5 space-y-4 flex flex-col shadow-2xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Globe className="w-4 h-4 text-emerald-600" />
            Fetch Public Policy URL
          </div>
          <p className="text-xs text-slate-500">
            Fetches publicly accessible PDF or HTML policy pages only. Automatically checks <code className="font-mono">robots.txt</code>,
            enforces per-domain rate limiting, never bypasses authentication, and detects duplicates via SHA-256 hash.
          </p>
          <div className="text-xs">
            <label className="block text-slate-600 font-medium mb-1">Public Document URL</label>
            <input
              type="url"
              required
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://example.org/public-policy.pdf"
              className="w-full px-3 py-2 border border-slate-200 rounded-lg"
            />
          </div>
          <div className="text-xs text-slate-500 bg-slate-50 border border-slate-200 rounded-lg p-3">
            <strong>Tip:</strong> Want to test right now? Run <code className="font-mono">python backend/scripts/generate_sample_pdfs.py</code> to generate watermarked synthetic sample PDFs in <code className="font-mono">sample_data/</code>, then upload them on the left.
          </div>
          <button
            type="submit"
            disabled={!urlInput || busy}
            className="mt-auto w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
          >
            {busy ? 'Fetching...' : 'Fetch & Ingest URL'}
          </button>
        </form>
      </div>

      {/* Ingestion Logs */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Ingestion Audit Logs</h2>
          <button onClick={refreshLogs} className="text-xs text-cyan-700 font-medium hover:underline">Refresh</button>
        </div>
        {logs.length === 0 ? (
          <div className="p-6 text-xs text-slate-400 text-center">No ingestion events yet.</div>
        ) : (
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="px-4 py-2.5">Target</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Size</th>
                <th className="px-4 py-2.5">SHA-256</th>
                <th className="px-4 py-2.5">Details</th>
                <th className="px-4 py-2.5">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="px-4 py-2.5 font-medium text-slate-800 max-w-xs truncate">{l.target_url_or_file}</td>
                  <td className="px-4 py-2.5 text-slate-600">{l.action_type}</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full border font-medium ${
                      l.status === 'success' ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : l.status === 'duplicate' ? 'bg-sky-50 text-sky-700 border-sky-200'
                      : 'bg-rose-50 text-rose-700 border-rose-200'
                    }`}>
                      {l.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">{formatBytes(l.bytes_processed)}</td>
                  <td className="px-4 py-2.5 font-mono text-[10px] text-slate-500">{l.sha256_hash ? l.sha256_hash.slice(0, 12) + '…' : '—'}</td>
                  <td className="px-4 py-2.5 text-slate-500 max-w-xs truncate">{l.error_message || 'OK'}</td>
                  <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">{formatDateTime(l.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
