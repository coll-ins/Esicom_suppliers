import { lazy, Suspense, useEffect } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import { useAuth } from './lib/auth'
import { can } from './lib/permissions'
import Login from './pages/Login'

const load = {
  Account: () => import('./pages/Account'),
  Audit: () => import('./pages/Audit'),
  Branding: () => import('./pages/Branding'),
  BrandingNew: () => import('./pages/BrandingNew'),
  BuyList: () => import('./pages/BuyList'),
  CreditNote: () => import('./pages/CreditNote'),
  Dashboard: () => import('./pages/Dashboard'),
  CustomerView: () => import('./pages/CustomerView'),
  Customers: () => import('./pages/Customers'),
  DayBook: () => import('./pages/DayBook'),
  DayBookDetail: () => import('./pages/DayBookDetail'),
  DocumentView: () => import('./pages/DocumentView'),
  Documents: () => import('./pages/Documents'),
  Expenses: () => import('./pages/Expenses'),
  Home: () => import('./pages/Home'),
  Leads: () => import('./pages/Leads'),
  Payments: () => import('./pages/Payments'),
  ProductView: () => import('./pages/ProductView'),
  QrCode: () => import('./pages/QrCode'),
  Reports: () => import('./pages/Reports'),
  Returns: () => import('./pages/Returns'),
  Sell: () => import('./pages/Sell'),
  Settings: () => import('./pages/Settings'),
  Services: () => import('./pages/Services'),
  Stock: () => import('./pages/Stock'),
  StockNew: () => import('./pages/StockNew'),
  Uploads: () => import('./pages/Uploads'),
}
const Account = lazy(load.Account)
const Audit = lazy(load.Audit)
const Branding = lazy(load.Branding)
const BrandingNew = lazy(load.BrandingNew)
const BuyList = lazy(load.BuyList)
const CreditNote = lazy(load.CreditNote)
const Dashboard = lazy(load.Dashboard)
const CustomerView = lazy(load.CustomerView)
const Customers = lazy(load.Customers)
const DayBook = lazy(load.DayBook)
const DayBookDetail = lazy(load.DayBookDetail)
const DocumentView = lazy(load.DocumentView)
const Documents = lazy(load.Documents)
const Expenses = lazy(load.Expenses)
const Home = lazy(load.Home)
const Leads = lazy(load.Leads)
const Payments = lazy(load.Payments)
const ProductView = lazy(load.ProductView)
const QrCode = lazy(load.QrCode)
const Reports = lazy(load.Reports)
const Returns = lazy(load.Returns)
const Sell = lazy(load.Sell)
const Settings = lazy(load.Settings)
const Services = lazy(load.Services)
const Stock = lazy(load.Stock)
const StockNew = lazy(load.StockNew)
const Uploads = lazy(load.Uploads)

export default function App() {
  const { me } = useAuth()
  useEffect(() => {
    const ping = () => { fetch('/ledger-api/health/', { credentials: 'include' }).catch(() => {}) }
    ping()
    const id = setInterval(ping, 10 * 60 * 1000)
    return () => clearInterval(id)
  }, [])
  // Load every screen file in the background after sign-in, so moving between
  // screens never waits for a download or shows a full blank screen.
  useEffect(() => {
    if (!me) return
    const preload = () => { Object.values(load).forEach((fn) => fn().catch(() => {})) }
    if ('requestIdleCallback' in window) {
      const id = window.requestIdleCallback(preload, { timeout: 1500 })
      return () => window.cancelIdleCallback(id)
    }
    const id = setTimeout(preload, 300)
    return () => clearTimeout(id)
  }, [me])
  if (me === undefined) {
    return <div className="grid min-h-dvh place-items-center"><Loading /></div>
  }
  if (me === null) return <Login />
  const home = can(me, 'report.view') ? <Home /> : <Navigate to="/sell" replace />
  return (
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
        <Route path="stock/new" element={<StockNew />} />
        <Route path="stock/:id" element={<ProductView />} />
        <Route path="buy-list" element={<BuyList />} />
        <Route path="reports" element={can(me, 'report.view') ? <Reports /> : <Navigate to="/" replace />} />
        <Route path="dashboard" element={can(me, 'report.view') ? <Dashboard /> : <Navigate to="/" replace />} />
        <Route path="day-book" element={can(me, 'report.view') ? <DayBook /> : <Navigate to="/" replace />} />
        <Route path="day-book/:date" element={can(me, 'report.view') ? <DayBookDetail /> : <Navigate to="/" replace />} />
        <Route path="services" element={can(me, 'sale.record') ? <Services /> : <Navigate to="/" replace />} />
        <Route path="expenses" element={can(me, 'expense.record') ? <Expenses /> : <Navigate to="/" replace />} />
        <Route path="returns" element={can(me, 'return.inspect') ? <Returns /> : <Navigate to="/" replace />} />
        <Route path="branding" element={can(me, 'sale.record') ? <Branding /> : <Navigate to="/" replace />} />
        <Route path="branding/new" element={can(me, 'sale.record') ? <BrandingNew /> : <Navigate to="/" replace />} />
        <Route path="leads" element={<Leads />} />
        <Route path="uploads" element={<Uploads />} />
        <Route path="qr" element={<QrCode />} />
        <Route path="account" element={<Account />} />
        {can(me, 'settings.manage') ? <Route path="settings" element={<Settings />} /> : null}
        {can(me, 'audit.view') ? <Route path="audit" element={<Audit />} /> : null}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
