// Navigation items shared by the sidebar and the phone tab bar.
// permission: server permission codename needed to see the link (Step 09).
export const NAV = [
  { to: '/', label: 'Home', icon: 'home', end: true, permission: 'report.view' },
  { to: '/dashboard', label: 'Dashboard', icon: 'dashboard', permission: 'report.view' },
  { to: '/sell', label: 'Record a sale', icon: 'sell', permission: 'sale.record' },
  { to: '/documents', label: 'Documents', icon: 'docs', permission: 'sale.record' },
  { to: '/customers', label: 'Customers', icon: 'customers', permission: 'sale.record' },
  { to: '/payments', label: 'Payments', icon: 'payments', permission: 'payment.record' },
  { to: '/stock', label: 'Stock', icon: 'stock', permission: 'stock.view' },
  { to: '/services', label: 'Services', icon: 'sell', permission: 'sale.record' },
  { to: '/buy-list', label: 'Buy list', icon: 'buy', permission: 'stock.view' },
  { to: '/returns', label: 'Returns', icon: 'returns', permission: 'return.inspect' },
  { to: '/branding', label: 'Branding', icon: 'branding', permission: 'sale.record' },
  { to: '/expenses', label: 'Expenses', icon: 'expense', permission: 'expense.record' },
  { to: '/day-book', label: 'Day book', icon: 'calendar', permission: 'report.view' },
  { to: '/reports', label: 'Reports', icon: 'reports', permission: 'report.view' },
  { to: '/quotations/new', label: 'New quotation', icon: 'quote', permission: 'sale.record' },
  { to: '/leads', label: 'Website leads', icon: 'leads', permission: 'sale.record' },
  { to: '/admin/visual-editor/', label: 'Edit website', icon: 'website', permission: 'report.view', external: true },
  { to: '/uploads', label: 'File uploads', icon: 'uploads', permission: 'sale.record' },
  { to: '/qr', label: 'Upload QR code', icon: 'qr', permission: 'sale.record' },
  { to: '/settings', label: 'Settings', icon: 'settings', permission: 'settings.manage' },
  { to: '/audit', label: 'Audit log', icon: 'audit', permission: 'audit.view' },
  { to: '/account', label: 'My account', icon: 'customers' },
]

// Phone bottom bar: the four things done most at the counter, plus everything else.
export const TABS = [
  { to: '/', label: 'Home', icon: 'home', end: true, permission: 'report.view' },
  { to: '/sell', label: 'Sell', icon: 'sell', permission: 'sale.record' },
  { to: '/documents', label: 'Documents', icon: 'docs', permission: 'sale.record' },
  { to: '/stock', label: 'Stock', icon: 'stock', permission: 'stock.view' },
  { to: '/services', label: 'Services', icon: 'sell', permission: 'sale.record' },
  { to: '/qr', label: 'QR', icon: 'qr', permission: 'sale.record' },
]
