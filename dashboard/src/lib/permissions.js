// UI checks use the permission list the server returns in /auth/me/.
// Hiding a control is convenience only; the server still enforces every permission.

export function can(me, codename) {
  return Boolean(me && Array.isArray(me.permissions) && me.permissions.includes(codename))
}

export function visibleItems(items, me) {
  return items.filter((item) => !item.permission || can(me, item.permission))
}

const ROLE_LABELS = {
  owner: 'Owner',
  admin: 'Admin',
  staff: 'Staff',
  delivery: 'Delivery person',
  customer: 'Customer',
  walk_in: 'Walk-in',
}

export function roleLabel(role) {
  return ROLE_LABELS[role] || 'Staff'
}
