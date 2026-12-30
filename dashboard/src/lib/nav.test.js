import { describe, expect, it } from 'vitest'
import { NAV, TABS } from './nav'
import { visibleItems } from './permissions'

// Same defaults as backend/ledger/permissions.py (G-10).
const ALL = [
  'users.manage', 'settings.manage', 'price.change', 'discount.give', 'cost.view', 'supplier.view',
  'sale.record', 'document.void', 'payment.record', 'return.inspect', 'stock.view', 'stock.receive',
  'stock.event.create', 'stock.event.post', 'stock.event.approve', 'expense.record', 'report.view',
  'report.profit', 'audit.view', 'credit_limit.change', 'refund.approve', 'period.reopen',
  'account_mapping.change', 'delivery_charge.override', 'delivery.view_all', 'delivery.view_assigned',
  'delivery.mark_delivered', 'backdate.any', 'backdate.7days', 'portal.self',
]
const ADMIN_DENIED = [
  'users.manage', 'settings.manage', 'price.change', 'discount.give', 'credit_limit.change',
  'refund.approve', 'period.reopen', 'account_mapping.change', 'delivery_charge.override',
  'stock.event.approve',
]
const PERMS = {
  owner: ALL,
  admin: ALL.filter((code) => !ADMIN_DENIED.includes(code)),
  staff: [
    'sale.record', 'document.void', 'payment.record', 'return.inspect', 'stock.view',
    'stock.receive', 'stock.event.create', 'delivery.view_assigned', 'delivery.mark_delivered',
    'backdate.7days',
  ],
  delivery: ['delivery.view_assigned', 'delivery.mark_delivered'],
}

const me = (role) => ({ role, permissions: PERMS[role] })
const links = (role, items = NAV) => visibleItems(items, me(role)).map((item) => item.to)

const EXPECTED = {
  owner: [
    '/', '/dashboard', '/sell', '/documents', '/customers', '/payments', '/stock', '/services',
    '/buy-list', '/returns', '/branding', '/expenses', '/day-book', '/reports', '/quotations/new',
    '/leads', '/admin/visual-editor/', '/uploads', '/qr', '/settings', '/audit', '/account',
  ],
  admin: [
    '/', '/dashboard', '/sell', '/documents', '/customers', '/payments', '/stock', '/services',
    '/buy-list', '/returns', '/branding', '/expenses', '/day-book', '/reports', '/quotations/new',
    '/leads', '/admin/visual-editor/', '/uploads', '/qr', '/audit', '/account',
  ],
  staff: [
    '/sell', '/documents', '/customers', '/payments', '/stock', '/services', '/buy-list', '/returns',
    '/branding', '/quotations/new', '/leads', '/uploads', '/qr', '/account',
  ],
  delivery: ['/account'],
}

describe('dashboard navigation by role', () => {
  it('gives the owner every link, including settings and audit', () => {
    expect(links('owner')).toEqual(EXPECTED.owner)
    expect(links('owner')).toContain('/settings')
    expect(links('owner')).toContain('/expenses')
    expect(links('owner')).toContain('/dashboard')
    expect(links('owner')).toContain('/admin/visual-editor/')
  })

  it('gives the admin every link except owner-only settings', () => {
    expect(links('admin')).toEqual(EXPECTED.admin)
    expect(links('admin')).not.toContain('/settings')
    expect(links('admin')).toContain('/expenses')
    expect(links('admin')).toContain('/returns')
    expect(links('admin')).toContain('/branding')
    expect(links('admin')).toContain('/audit')
    expect(links('admin')).toContain('/admin/visual-editor/')
  })

  it('gives staff only operational links, with no reports, dashboard, expenses, audit or settings', () => {
    expect(links('staff')).toEqual(EXPECTED.staff)
    for (const hidden of ['/', '/dashboard', '/reports', '/expenses', '/audit', '/settings', '/admin/visual-editor/']) {
      expect(links('staff')).not.toContain(hidden)
    }
    expect(links('staff')).toContain('/returns')
    expect(links('staff')).toContain('/branding')
    expect(links('staff')).toContain('/sell')
  })

  it('gives the delivery person only the account link', () => {
    expect(links('delivery')).toEqual(EXPECTED.delivery)
  })

  it('matches visibleItems to each permission for every link', () => {
    for (const role of Object.keys(PERMS)) {
      for (const item of NAV) {
        const allowed = !item.permission || PERMS[role].includes(item.permission)
        expect(links(role).includes(item.to), `${role} ${item.to}`).toBe(allowed)
      }
    }
  })

  it('keeps the phone tab bar to the counter links per permission', () => {
    expect(links('owner', TABS)).toEqual(['/', '/sell', '/documents', '/stock', '/services', '/qr'])
    expect(links('admin', TABS)).toEqual(['/', '/sell', '/documents', '/stock', '/services', '/qr'])
    expect(links('staff', TABS)).toEqual(['/sell', '/documents', '/stock', '/services', '/qr'])
    expect(links('delivery', TABS)).toEqual([])
  })

  it('has no duplicate routes and every link has a label and icon', () => {
    const routes = NAV.map((item) => item.to)
    expect(new Set(routes).size).toBe(routes.length)
    for (const item of [...NAV, ...TABS]) {
      expect(item.label).toBeTruthy()
      expect(item.icon).toBeTruthy()
    }
  })
})
