import { Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { roleLabel, visibleItems } from '../lib/permissions'
import { NAV } from '../lib/nav'
import { Icon } from './icons'
import { Loading, Roll, asset } from './ui'

const fullLinkCls = ({ isActive }) =>
  `flex min-h-11 items-center gap-3 rounded-[var(--radius-control)] border-l-2 px-3 text-[15px] font-bold transition-colors duration-150 ${
    isActive ? 'border-[var(--color-gold-bright)] bg-white text-navy' : 'border-transparent text-white/65 hover:bg-white/10 hover:text-white'
  }`

const railLinkCls = ({ isActive }) =>
  `grid size-11 place-items-center rounded-[var(--radius-control)] transition-colors duration-150 ${
    isActive ? 'bg-white text-navy' : 'text-white/70 hover:bg-white/10 hover:text-white'
  }`

// Menu chunks: fewer items to scan at one time.
const MENU_GROUPS = [
  { label: 'Counter', to: ['/', '/dashboard', '/sell', '/documents', '/customers', '/payments'] },
  { label: 'Stock and jobs', to: ['/stock', '/buy-list', '/returns', '/branding', '/services'] },
  { label: 'Books', to: ['/expenses', '/day-book', '/reports'] },
  { label: 'More', to: ['/quotations/new', '/leads', '/admin/visual-editor/', '/uploads', '/qr', '/settings', '/audit', '/account'] },
]

function NavList({ me, onNavigate }) {
  const items = visibleItems(NAV, me)
  return (
    <nav aria-label="Main" className="grid gap-0.5">
      {MENU_GROUPS.map((g) => {
        const links = items.filter((n) => g.to.includes(n.to))
        if (!links.length) return null
        return (
          <div key={g.label} className="grid gap-0.5">
            <div className="px-3 pb-1 pt-3 text-[11px] font-bold uppercase tracking-[0.1em] text-white/40">{g.label}</div>
            {links.map((n) => n.external ? (
              <a key={n.to} href={n.to} className={fullLinkCls({ isActive: false })} onClick={onNavigate} title={n.label}>
                <Icon name={n.icon} /> <Roll text={n.label} />
              </a>
            ) : (
              <NavLink key={n.to} to={n.to} end={n.end} className={fullLinkCls} onClick={onNavigate} title={n.label}>
                <Icon name={n.icon} /> <Roll text={n.label} />
              </NavLink>
            ))}
          </div>
        )
      })}
    </nav>
  )
}

function RailNav({ me }) {
  return (
    <nav aria-label="Main" className="grid gap-1 overflow-y-auto sidebar-scroll">
      {visibleItems(NAV, me).map((n) => n.external ? (
        <a key={n.to} href={n.to} className={railLinkCls({ isActive: false })} title={n.label}>
          <Icon name={n.icon} />
        </a>
      ) : (
        <NavLink key={n.to} to={n.to} end={n.end} className={railLinkCls} title={n.label}>
          <Icon name={n.icon} />
        </NavLink>
      ))}
    </nav>
  )
}

function Who({ me, logout }) {
  return (
    <div className="mt-auto grid gap-2 border-t border-white/12 pt-4">
      <div className="px-3 text-sm text-white/70">
        <div className="font-bold text-white">{me.name}</div>
        {roleLabel(me.role)}
      </div>
      <button type="button" onClick={logout} className="flex min-h-11 items-center gap-3 rounded-[var(--radius-control)] px-3 text-[15px] font-bold text-white/75 hover:bg-white/8 hover:text-white">
        <Icon name="logout" /> Log out
      </button>
    </div>
  )
}

export default function Layout() {
  const { me, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const [routeKey, setRouteKey] = useState(0)
  const location = useLocation()
  useEffect(() => { setOpen(false); setRouteKey((k) => k + 1) }, [location.pathname])

  return (
    <div className="min-h-dvh">
      {routeKey > 0 ? <span key={routeKey} className="route-sweep no-print" aria-hidden="true" /> : null}
      {/* Collapsed icon rail on every screen size */}
      <aside className="no-print fixed inset-y-0 left-0 z-30 flex w-16 flex-col items-center gap-2 border-r border-white/10 bg-navy py-3 sidebar-scroll">
        <button type="button" onClick={() => setOpen(true)} className="grid size-11 place-items-center rounded-md text-white hover:bg-white/10" aria-label="Open menu">
          <Icon name="menu" className="size-6" />
        </button>
        <RailNav me={me} />
      </aside>

      {open ? (
        <div className="no-print fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-navy/40" aria-label="Close menu" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] flex-col gap-5 overflow-y-auto bg-navy p-4 text-white sidebar-scroll">
            <div className="flex items-center justify-between">
              <Brand onClick={() => setOpen(false)} />
              <button type="button" onClick={() => setOpen(false)} className="grid size-11 place-items-center rounded-md hover:bg-white/10" aria-label="Close menu">
                <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
              </button>
            </div>
            <NavList me={me} onNavigate={() => setOpen(false)} />
            <Who me={me} logout={logout} />
          </div>
        </div>
      ) : null}

      <main id="main" className="min-w-0 ml-16">
        <div className="mx-auto w-full max-w-[1280px] px-4 pb-12 pt-5 sm:px-6 lg:px-10 lg:pt-8 sidebar-scroll">
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </div>
      </main>
    </div>
  )
}

function Brand({ onClick }) {
  return (
    <Link to="/" onClick={onClick} className="flex items-center gap-3 rounded-[var(--radius-control)] px-1 no-underline">
      <img src={asset('images/logo.png')} alt="" className="size-9 shrink-0" />
      <div className="leading-tight">
        <div className="font-display text-[17px] font-bold tracking-[-0.02em]">Esicom Suppliers</div>
      </div>
    </Link>
  )
}
