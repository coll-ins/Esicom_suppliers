import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { roleLabel, visibleItems } from '../lib/permissions'
import { NAV, TABS } from '../lib/nav'
import { Icon } from './icons'

const fullLinkCls = ({ isActive }) =>
  `flex min-h-11 items-center gap-3 rounded-[var(--radius-control)] border-l-2 px-3 text-[15px] font-bold transition-colors duration-150 ${
    isActive ? 'border-[var(--color-gold-bright)] bg-white text-navy' : 'border-transparent text-white/65 hover:bg-white/10 hover:text-white'
  }`

const railLinkCls = ({ isActive }) =>
  `grid size-11 place-items-center rounded-[var(--radius-control)] transition-colors duration-150 ${
    isActive ? 'bg-white text-navy' : 'text-white/70 hover:bg-white/10 hover:text-white'
  }`

function NavList({ me, onNavigate }) {
  return (
    <nav aria-label="Main" className="grid gap-0.5">
      {visibleItems(NAV, me).map((n) => (
        <NavLink key={n.to} to={n.to} end={n.end} className={fullLinkCls} onClick={onNavigate} title={n.label}>
          <Icon name={n.icon} /> {n.label}
        </NavLink>
      ))}
    </nav>
  )
}

function RailNav({ me }) {
  return (
    <nav aria-label="Main" className="grid gap-1 overflow-y-auto sidebar-scroll">
      {visibleItems(NAV, me).map((n) => (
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
  const location = useLocation()
  useEffect(() => setOpen(false), [location.pathname])

  return (
    <div className="min-h-dvh">
      {/* Desktop collapsed icon rail */}
      <aside className="no-print hidden lg:flex fixed inset-y-0 left-0 z-30 w-16 flex-col items-center gap-2 border-r border-white/10 bg-navy py-3 sidebar-scroll">
        <button type="button" onClick={() => setOpen(true)} className="grid size-11 place-items-center rounded-md text-white hover:bg-white/10" aria-label="Open menu">
          <Icon name="menu" className="size-6" />
        </button>
        <RailNav me={me} />
      </aside>

      {/* Phone-only header */}
      <header className="no-print sticky top-0 z-20 flex items-center gap-3 border-b-2 border-navy bg-white px-4 py-2 lg:hidden">
        <button type="button" onClick={() => setOpen(true)} className="grid size-11 place-items-center rounded-md hover:bg-pale" aria-label="Open menu">
          <Icon name="menu" className="size-6" />
        </button>
      </header>

      {open ? (
        <div className="no-print fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-navy/40" aria-label="Close menu" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] flex-col gap-5 overflow-y-auto bg-navy p-4 text-white sidebar-scroll">
            <div className="flex items-center justify-between">
              <Brand />
              <button type="button" onClick={() => setOpen(false)} className="grid size-11 place-items-center rounded-md hover:bg-white/10" aria-label="Close menu">
                <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
              </button>
            </div>
            <NavList me={me} onNavigate={() => setOpen(false)} />
            <Who me={me} logout={logout} />
          </div>
        </div>
      ) : null}

      <main id="main" className="mx-auto w-full max-w-[1280px] px-4 pb-28 pt-5 sm:px-6 lg:ml-16 lg:px-10 lg:pb-12 lg:pt-8 sidebar-scroll">
        <Outlet />
      </main>

      <nav aria-label="Quick" className="no-print fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-white pb-[env(safe-area-inset-bottom)] lg:hidden">
        {visibleItems(TABS, me).map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            end={t.end}
            className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-0.5 border-t-2 text-[11px] font-bold ${isActive ? 'border-[var(--color-gold)] text-navy' : 'border-transparent text-muted'}`}
          >
            {({ isActive }) => (
              <>
                <span className={`grid h-7 w-12 place-items-center rounded-[var(--radius-control)] ${isActive ? 'bg-paper' : ''}`}><Icon name={t.icon} /></span>
                {t.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}

function Brand() {
  return (
    <div className="flex items-center gap-3 px-1">
      <svg viewBox="0 0 32 32" className="size-9 shrink-0" aria-hidden="true">
        <path d="M16 2 30 16 16 30 2 16z" fill="var(--color-gold-bright)" stroke="var(--color-navy)" strokeWidth="1.5" />
        <path d="M16 9 23 16 16 23 9 16z" fill="var(--color-navy)" />
      </svg>
      <div className="leading-tight">
        <div className="font-display text-[17px] font-bold tracking-[-0.02em]">Esicom Suppliers</div>
      </div>
    </div>
  )
}
