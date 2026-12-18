import { lazy, Suspense, useEffect } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import { useAuth } from './lib/auth'
import { can } from './lib/permissions'
import Login from './pages/Login'
const Account = lazy(() => import('./pages/Account'))
const Audit = lazy(() => import('./pages/Audit'))
const Branding = lazy(() => import('./pages/Branding'))
const BuyList = lazy(() => import('./pages/BuyList'))
const CreditNote = lazy(() => import('./pages/CreditNote'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const CustomerView = lazy(() => import('./pages/CustomerView'))
const Customers = lazy(() => import('./pages/Customers'))
const DocumentView = lazy(() => import('./pages/DocumentView'))
const Documents = lazy(() => import('./pages/Documents'))
const Expenses = lazy(() => import('./pages/Expenses'))
const Home = lazy(() => import('./pages/Home'))
const Leads = lazy(() => import('./pages/Leads'))
const Payments = lazy(() => import('./pages/Payments'))
const ProductView = lazy(() => import('./pages/ProductView'))
const QrCode = lazy(() => import('./pages/QrCode'))
const Reports = lazy(() => import('./pages/Reports'))
const Returns = lazy(() => import('./pages/Returns'))
const Sell = lazy(() => import('./pages/Sell'))
const Settings = lazy(() => import('./pages/Settings'))
const Stock = lazy(() => import('./pages/Stock'))
const Uploads = lazy(() => import('./pages/Uploads'))

export default function App() {
  const { me } = useAuth()
  useEffect(() => {
    const ping = () => { fetch('/ledger-api/health/', { credentials: 'include' }).catch(() => {}) }
    ping()
    const id = setInterval(ping, 10 * 60 * 1000)
    return () => clearInterval(id)
  }, [])
  if (me === undefined) {
    return <div className="grid min-h-dvh place-items-center"><Loading /></div>
  }
  if (me === null) return <Login />
  const home = can(me, 'report.view') ? <Home /> : <Navigate to="/sell" replace />
  return (
    <Suspense fallback={<div className="grid min-h-dvh place-items-center"><Loading /></div>}>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={home} />
        <Route path="sell" element={<Sell mode="sale" />} />
        <Route path="quotations/new" element={<Sell mode="quotation" />} />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/:id" element={<DocumentView />} />
        <Route path="documents/:id/credit-note" element={<CreditNote />} />
        <Route path="customers" element={<Customers />} />
        <Route path="customers/:id" element={<CustomerView />} />
        <Route path="payments" element={<Payments />} />
        <Route path="stock" element={<Stock />} />
        <Route path="stock/:id" element={<ProductView />} />
        <Route path="buy-list" element={<BuyList />} />
        <Route path="reports" element={can(me, 'report.view') ? <Reports /> : <Navigate to="/" replace />} />
        <Route path="dashboard" element={can(me, 'report.view') ? <Dashboard /> : <Navigate to="/" replace />} />
        <Route path="expenses" element={can(me, 'expense.record') ? <Expenses /> : <Navigate to="/" replace />} />
        <Route path="returns" element={can(me, 'return.inspect') ? <Returns /> : <Navigate to="/" replace />} />
        <Route path="branding" element={can(me, 'sale.record') ? <Branding /> : <Navigate to="/" replace />} />
        <Route path="leads" element={<Leads />} />
        <Route path="uploads" element={<Uploads />} />
        <Route path="qr" element={<QrCode />} />
        <Route path="account" element={<Account />} />
        {can(me, 'settings.manage') ? <Route path="settings" element={<Settings />} /> : null}
        {can(me, 'audit.view') ? <Route path="audit" element={<Audit />} /> : null}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
    </Suspense>
  )
}
