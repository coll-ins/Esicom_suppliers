import { describe, expect, it } from 'vitest'
import { can, roleLabel, visibleItems } from './permissions'

const PERMS = {
  owner: [
    'users.manage',
    'settings.manage',
    'price.change',
    'discount.give',
    'refund.approve',
    'report.view',
    'audit.view',
    'sale.record',
    'stock.view',
  ],
  admin: ['report.view', 'audit.view', 'sale.record', 'stock.view', 'cost.view'],
  staff: ['sale.record', 'payment.record', 'stock.view', 'stock.event.create'],
  delivery: ['delivery.view_assigned', 'delivery.mark_delivered'],
  customer: ['portal.self'],
}

const me = (role) => ({ role, permissions: PERMS[role] })

const NAV = [
  { to: '/', label: 'Home', permission: 'report.view' },
  { to: '/sell', label: 'Record a sale', permission: 'sale.record' },
  { to: '/stock', label: 'Stock', permission: 'stock.view' },
  { to: '/reports', label: 'Reports', permission: 'report.view' },
  { to: '/settings', label: 'Settings', permission: 'settings.manage' },
  { to: '/audit', label: 'Audit log', permission: 'audit.view' },
  { to: '/account', label: 'My account' },
]

describe('role permission UI checks', () => {
  it('hides owner-only settings from admin and staff', () => {
    expect(visibleItems(NAV, me('owner')).map((n) => n.label)).toContain('Settings')
    expect(visibleItems(NAV, me('admin')).map((n) => n.label)).not.toContain('Settings')
    expect(visibleItems(NAV, me('staff')).map((n) => n.label)).not.toContain('Settings')
  })

  it('denies owner-reserved actions to admin and staff in the UI', () => {
    for (const code of ['users.manage', 'settings.manage', 'price.change', 'discount.give', 'refund.approve']) {
      expect(can(me('admin'), code)).toBe(false)
      expect(can(me('staff'), code)).toBe(false)
      expect(can(me('owner'), code)).toBe(true)
    }
  })

  it('hides company reports and audit from staff', () => {
    const labels = visibleItems(NAV, me('staff')).map((n) => n.label)
    expect(labels).not.toContain('Home')
    expect(labels).not.toContain('Reports')
    expect(labels).not.toContain('Audit log')
    expect(labels).toContain('Record a sale')
    expect(can(me('staff'), 'audit.view')).toBe(false)
    expect(can(me('staff'), 'report.view')).toBe(false)
  })

  it('allows admin audit history (G-25) but not staff', () => {
    expect(can(me('admin'), 'audit.view')).toBe(true)
    expect(visibleItems(NAV, me('admin')).map((n) => n.label)).toContain('Audit log')
    expect(visibleItems(NAV, me('staff')).map((n) => n.label)).not.toContain('Audit log')
  })

  it('shows delivery and customer only their scoped screens', () => {
    expect(visibleItems(NAV, me('delivery')).map((n) => n.label)).toEqual(['My account'])
    expect(visibleItems(NAV, me('customer')).map((n) => n.label)).toEqual(['My account'])
    expect(can(me('delivery'), 'sale.record')).toBe(false)
    expect(can(me('customer'), 'report.view')).toBe(false)
    expect(can({ role: 'staff' }, 'sale.record')).toBe(false)
    expect(roleLabel('delivery')).toBe('Delivery person')
  })
})
