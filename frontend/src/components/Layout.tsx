import React, { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import {
  AlertTriangle,
  Bell,
  Bot,
  CheckCircle2,
  CheckSquare,
  Columns3,
  Database,
  FileSearch,
  FileText,
  GitCompare,
  History,
  Landmark,
  LayoutDashboard,
  Menu,
  Scale,
  Settings,
  ShieldAlert,
  UploadCloud,
  X,
} from 'lucide-react'
import { api } from '../lib/api'
import type { HealthStatus, NotificationItem } from '../types/api'

const NAV_GROUPS = [
  {
    label: 'Start Here',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/ingest', label: 'Upload Policy', icon: UploadCloud },
      { to: '/policies', label: 'All Policies', icon: FileSearch },
    ],
  },
  {
    label: 'Compare & Check',
    items: [
      { to: '/comparison', label: 'Compare Payers', icon: Columns3 },
      { to: '/conflicts', label: 'Policy Conflicts', icon: GitCompare },
      { to: '/risks', label: 'Integrity Risks', icon: ShieldAlert },
      { to: '/medicare', label: 'Medicare Baseline', icon: Landmark },
    ],
  },
  {
    label: 'Track & Ask AI',
    items: [
      { to: '/changes', label: 'Policy Updates', icon: History },
      { to: '/ambiguity', label: 'Unclear Rules', icon: AlertTriangle },
      { to: '/assistant', label: 'AI Assistant', icon: Bot },
    ],
  },
  {
    label: 'Quality & Setup',
    items: [
      { to: '/validation', label: 'Validation', icon: CheckSquare },
      { to: '/reports', label: 'Export Reports', icon: FileText },
      { to: '/settings', label: 'Sources & Settings', icon: Settings },
    ],
  },
]

export function AppLayout() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [notifOpen, setNotifOpen] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    api.get<HealthStatus>('/api/health').then(setHealth).catch(() => setHealth(null))
    api.get<NotificationItem[]>('/api/notifications').then(setNotifications).catch(() => {})
  }, [])

  const unread = notifications.filter((n) => !n.is_read).length

  const markRead = async (id: number) => {
    await api.post(`/api/notifications/${id}/read`)
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)))
  }

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white border-r border-blue-100 text-slate-700">
      <div className="px-5 py-4 border-b border-blue-100 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-600 to-emerald-500 flex items-center justify-center text-white shadow-sm">
            <Scale className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-slate-900 leading-none">
              Payer Intelligence
            </div>
            <div className="text-[11px] font-medium text-emerald-600 mt-1">
              Policy &amp; Integrity AI
            </div>
          </div>
        </div>
        <button className="lg:hidden text-slate-400 hover:text-slate-700" onClick={() => setMobileOpen(false)}>
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-3 mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              {group.label}
            </div>
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] font-medium transition-all ${
                        isActive
                          ? 'bg-blue-50 text-blue-700 border border-blue-200 shadow-2xs'
                          : 'text-slate-600 hover:text-blue-700 hover:bg-blue-50/50 border border-transparent'
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3.5 m-3 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] text-slate-600 space-y-1.5">
        <div className="flex items-center gap-1.5 font-semibold text-slate-800">
          <Database className="w-3.5 h-3.5 text-blue-600" />
          <span>
            {health
              ? health.database.dialect === 'postgresql'
                ? 'PostgreSQL Connected'
                : 'Local Dev Database'
              : 'Connecting...'}
          </span>
        </div>
        <div className="truncate">
          AI Mode: <span className="font-medium text-slate-800">{health?.llm_provider || '—'}</span>
        </div>
        <div className="truncate flex items-center gap-1">
          <span>OCR:</span>
          <span className={`font-medium ${health?.ocr.available ? 'text-emerald-600' : 'text-slate-500'}`}>
            {health ? (health.ocr.available ? 'Ready' : 'Optional (Not installed)') : '—'}
          </span>
        </div>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen flex bg-[#f4f8fc]">
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">{sidebarContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 h-full">{sidebarContent}</div>
          <div className="flex-1 bg-slate-900/40 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-14 bg-white/95 backdrop-blur-xs border-b border-blue-100 px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button className="lg:hidden text-slate-600" onClick={() => setMobileOpen(true)}>
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-sm font-medium text-slate-600 hidden sm:inline">
              Healthcare Policy Benchmarking &amp; Payment Integrity
            </span>
          </div>

          <div className="flex items-center gap-3">
            {health && (
              <span
                className={`hidden md:inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border ${
                  health.database.connected
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-rose-50 text-rose-700 border-rose-200'
                }`}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {health.database.connected ? 'System Ready' : 'API Offline'}
              </span>
            )}

            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative p-2 rounded-xl text-slate-600 hover:bg-blue-50 hover:text-blue-700 transition-colors"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {unread > 0 && (
                  <span className="absolute top-1 right-1 w-4 h-4 rounded-full bg-blue-600 text-white text-[10px] font-semibold flex items-center justify-center">
                    {unread > 9 ? '9+' : unread}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 bg-white border border-blue-100 rounded-2xl shadow-lg overflow-hidden z-40">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-800">Notifications</span>
                    <button className="text-[11px] text-blue-600 hover:underline" onClick={() => setNotifOpen(false)}>
                      Close
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-xs text-slate-500 text-center">No notifications yet.</div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className={`px-4 py-3 text-xs ${n.is_read ? 'bg-white' : 'bg-blue-50/50'}`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold text-slate-800">{n.title}</span>
                            {!n.is_read && (
                              <button onClick={() => markRead(n.id)} className="text-[11px] text-emerald-600 font-medium hover:underline shrink-0">
                                Mark read
                              </button>
                            )}
                          </div>
                          <p className="text-slate-600 mt-0.5">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-7 max-w-[1400px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
