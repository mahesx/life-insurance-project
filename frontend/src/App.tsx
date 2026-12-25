import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/Layout'
import { DashboardPage } from './pages/DashboardPage'
import { PoliciesPage } from './pages/PoliciesPage'
import { PolicyDetailPage } from './pages/PolicyDetailPage'
import { IngestionPage } from './pages/IngestionPage'
import { ComparisonPage } from './pages/ComparisonPage'
import { ConflictsPage } from './pages/ConflictsPage'
import { RisksPage } from './pages/RisksPage'
import { MedicarePage } from './pages/MedicarePage'
import { ChangesPage } from './pages/ChangesPage'
import { AssistantPage } from './pages/AssistantPage'
import { ValidationPage } from './pages/ValidationPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/policies" element={<PoliciesPage />} />
          <Route path="/policies/:id" element={<PolicyDetailPage />} />
          <Route path="/ingest" element={<IngestionPage />} />
          <Route path="/comparison" element={<ComparisonPage />} />
          <Route path="/conflicts" element={<ConflictsPage />} />
          <Route path="/risks" element={<RisksPage mode="payment_integrity" />} />
          <Route path="/medicare" element={<MedicarePage />} />
          <Route path="/changes" element={<ChangesPage />} />
          <Route path="/ambiguity" element={<RisksPage mode="ambiguity" />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/validation" element={<ValidationPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
