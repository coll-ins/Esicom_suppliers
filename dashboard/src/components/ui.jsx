import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { kes, num } from '../lib/money'

const ease = 'transition-[background-color,border-color,color,transform] duration-150 ease-[var(--ease-soft)]'

// Arrow relay: one arrow leaves and the next follows it.
export function ArrowRelay({ dir = 'right' }) {
  const d = dir === 'left' ? 'M15 18l-6-6 6-6' : 'M9 18l6-6-6-6'
  return (
    <span className={`arrow-relay${dir === 'left' ? ' arrow-left' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" className="arrow-a" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
      <svg viewBox="0 0 24 24" className="arrow-b" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
    </span>
  )
}

// Letter roll: letters roll up to the next copy on hover.
export function Roll({ text }) {
  return (
    <span className="roll" aria-label={text}>
      {[...text].map((ch, i) => (
        <span key={i} className="roll-char" style={{ '--d': `${i * 22}ms` }} aria-hidden="true">
          <span className="roll-in">{ch === ' ' ? '\u00a0' : ch}</span>
          <span className="roll-out">{ch === ' ' ? '\u00a0' : ch}</span>
        </span>
      ))}
    </span>
  )
}

// Tracing outline: a line draws around a card on hover.
export function TraceLine() {
  return (
    <svg className="trace-line" aria-hidden="true">
      <rect pathLength="100" />
    </svg>
  )
}

export function Button({ variant = 'primary', loading, children, className = '', arrow, ...props }) {
  const styles = {
    primary: 'bg-navy text-white border border-navy hover:border-blue hover:bg-blue',
    secondary: 'sq-fill bg-white text-navy border border-navy/25 hover:border-navy',
    danger: 'bg-white text-danger border border-danger/40 hover:bg-danger-bg',
    quiet: 'text-blue hover:bg-pale',
  }
  return (
    <button
      className={`group inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-control)] px-4 py-2.5 text-[15px] font-bold active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55 ${arrow ? 'send' : ''} ${ease} ${styles[variant]} ${className}`}
      {...props}
      disabled={loading || props.disabled}
      aria-busy={loading || undefined}
    >
      {loading ? <Spinner /> : null}
      {typeof children === 'string' ? <Roll text={children} /> : children}
      {arrow ? <ArrowRelay dir={arrow} /> : null}
    </button>
  )
}

export function ButtonLink({ to, href, variant = 'secondary', children, className = '', arrow, ...props }) {
  const styles = {
    primary: 'bg-navy text-white border border-navy hover:border-blue hover:bg-blue',
    secondary: 'sq-fill bg-white text-navy border border-navy/25 hover:border-navy',
  }
  const cls = `group inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-control)] px-4 py-2.5 text-[15px] font-bold no-underline ${ease} ${styles[variant]} ${className}`
  const inner = <>{typeof children === 'string' ? <Roll text={children} /> : children}{arrow ? <ArrowRelay dir={arrow} /> : null}</>
  if (href) return <a href={href} className={cls} {...props}>{inner}</a>
  return <Link to={to} className={cls} {...props}>{inner}</Link>
}

export function Spinner() {
  return <span className="inline-block size-4 animate-spin rounded-full border-2 border-current border-r-transparent" aria-hidden="true" />
}

// Labelled back button, top-left, 44px tall. Uses history when there is one.
export function BackLink({ to, label }) {
  const navigate = useNavigate()
  return (
    <button
      type="button"
      onClick={() => (window.history.length > 1 ? navigate(-1) : navigate(to))}
      className={`no-print group -ml-2 mb-2 inline-flex min-h-11 items-center gap-1.5 rounded-[var(--radius-control)] px-2 text-[15px] font-bold text-navy hover:bg-pale hover:text-blue ${ease}`}
    >
      <ArrowRelay dir="left" />
      <Roll text={`Back to ${label}`} />
    </button>
  )
}

export function PageHeader({ title, back, actions, children }) {
  return (
    <header className="mb-7 border-b border-line pb-5">
      {back}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="mb-3 h-[3px] w-10 bg-[var(--color-gold)]" aria-hidden="true" />
          <h1 className="text-[30px] leading-[1.05] tracking-[-0.035em] sm:text-[38px]">{title}</h1>
          {children ? <div className="mt-2 max-w-[72ch] text-[15px] text-muted sm:text-base">{children}</div> : null}
        </div>
        {actions ? <div className="no-print flex flex-wrap gap-2">{actions}</div> : null}
      </div>
    </header>
  )
}

export function Card({ children, className = '', ...props }) {
  const pad = /(^|\s)p-\d/.test(className) ? '' : 'p-5'
  return <section className={`trace relative rounded-[var(--radius-card)] border border-line border-t-2 border-t-navy bg-white ${pad} ${className}`} {...props}>{children}<TraceLine /></section>
}

// Square figure card: label, big value, optional note. Cards sit side by side (2 on a phone).
export function Stat({ label, value, sub, to, tone, className = '' }) {
  const body = (
    <span className="flex h-full flex-col justify-between gap-2">
      <span className="text-[13px] leading-tight text-muted sm:text-[15px]">{label}</span>
      <span>
        <span className={`block font-display text-[17px] font-bold leading-tight tnum sm:text-[26px] ${tone === 'danger' ? 'text-danger' : ''}`}>{value}</span>
        {sub ? <span className="mt-1 block text-[11px] leading-snug text-muted sm:mt-1.5 sm:text-[13px]">{sub}</span> : null}
      </span>
    </span>
  )
  const cls = `block aspect-square rounded-[var(--radius-card)] border border-line bg-white p-3 sm:p-[18px] ${className}`
  return to ? (
    <Link to={to} className={`${cls} trace lift relative transition-colors duration-150 hover:border-blue`}>{body}<TraceLine /></Link>
  ) : (
    <div className={cls}>{body}</div>
  )
}

export function Field({ label, hint, error, optional, children, className = '' }) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const errId = error ? `${id}-err` : undefined
  const describedBy = [hintId, errId].filter(Boolean).join(' ') || undefined
  return (
    <div className={`grid min-w-0 gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-[12px] font-bold uppercase tracking-[0.08em]">
        {label} {optional ? <span className="font-normal normal-case tracking-normal text-muted">(optional)</span> : null}
      </label>
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
      {hint ? <span id={hintId} className="text-sm text-muted">{hint}</span> : null}
      {error ? <span id={errId} className="text-sm text-danger">{error}</span> : null}
    </div>
  )
}

const control = 'w-full min-w-0 min-h-11 rounded-[var(--radius-control)] border border-line bg-white px-3 py-2.5 text-navy placeholder:text-muted/70 aria-[invalid=true]:border-danger focus:border-blue focus:outline-none focus-visible:outline-2 focus-visible:outline-blue'

export function Input(props) {
  return <input className={`${control} tnum`} {...props} />
}

// Password field with a show/hide toggle. Keeps the autoComplete value the browser needs
// to offer to save and autofill the password (current-password / new-password).
export function PasswordInput(props) {
  const [shown, setShown] = useState(false)
  return (
    <div className="relative">
      <input className={`${control} pr-12`} {...props} type={shown ? 'text' : 'password'} />
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        aria-label={shown ? 'Hide password' : 'Show password'}
        aria-pressed={shown}
        className="absolute inset-y-0 right-0 grid w-11 place-items-center text-muted hover:text-navy"
      >
        {shown ? (
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
            <circle cx="12" cy="12" r="3" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M2 12s3.5-7 10-7c2.1 0 3.9.6 5.4 1.5M22 12s-3.5 7-10 7c-2.1 0-3.9-.6-5.4-1.5" />
            <path d="M3 3l18 18" />
            <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
          </svg>
        )}
      </button>
    </div>
  )
}

export function Select({ children, ...props }) {
  return <select className={`${control} appearance-none bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-9`} style={{ backgroundImage: "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2365768a' stroke-width='2'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E\")" }} {...props}>{children}</select>
}

export function TextArea(props) {
  return <textarea className={`${control} min-h-24`} {...props} />
}

export function Check({ label, hint, checked, onChange, disabled }) {
  const id = useId()
  return (
    <label htmlFor={id} className={`flex min-h-11 cursor-pointer items-start gap-3 py-1 ${disabled ? 'opacity-55' : ''}`}>
      <input id={id} type="checkbox" className="mt-1 size-5 accent-[var(--color-navy)]" checked={!!checked} onChange={(e) => onChange(e.target.checked)} disabled={disabled} />
      <span><span className="font-bold">{label}</span>{hint ? <span className="block text-sm text-muted">{hint}</span> : null}</span>
    </label>
  )
}

// Segmented choice: one tap, big targets.
export function Choice({ value, onChange, options, label }) {
  return (
    <div role="radiogroup" aria-label={label} className="grid auto-cols-fr grid-flow-col gap-1 rounded-[var(--radius-control)] border border-navy/20 bg-paper p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          disabled={o.disabled}
          onClick={() => onChange(o.value)}
          className={`min-h-11 whitespace-nowrap rounded-[var(--radius-control)] px-2 text-[14px] font-bold disabled:opacity-40 sm:px-3 sm:text-[15px] ${ease} ${value === o.value ? 'hop bg-navy text-white' : 'sq-fill text-navy'}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

// The invoice's navy total band, reused across the app.
export function Band({ label, amount, sub, className = '' }) {
  return (
    <div className={`flex items-center justify-between gap-3 rounded-[var(--radius-control)] border-l-[3px] border-[var(--color-gold)] bg-navy px-4 py-3.5 text-white ${className}`}>
      <div>
        <div className="text-[12px] font-bold uppercase tracking-[0.1em] text-white/70">{label}</div>
        {sub ? <div className="mt-0.5 text-sm text-white/55">{sub}</div> : null}
      </div>
      <div className="font-display text-[24px] font-bold tracking-[-0.02em] text-[var(--color-gold-bright)] tnum">{typeof amount === 'number' ? kes(amount) : amount}</div>
    </div>
  )
}

// A row of named horizontal bars: one hue per job (magnitude = blue, de-emphasised = muted,
// good/bad outcome = ok/danger), never color-only — every bar carries its own text label and
// value, so nothing depends on telling hues apart. Hover/focus shows the exact figure.
export function Bars({ rows, formatValue = num, labelWidth = 'w-24' }) {
  const max = Math.max(1, ...rows.map((r) => Math.abs(r.value)))
  return (
    <ul className="grid gap-2">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 text-[15px]">
          <span className={`truncate text-muted ${labelWidth}`} title={r.label}>{r.label}</span>
                      <span className="h-3 rounded-[var(--radius-control)] bg-pale">
            <span
              tabIndex={0}
              title={formatValue(r.value)}
              className="block h-3 origin-left rounded-[var(--radius-control)] transition-transform duration-200 ease-[var(--ease-soft)] hover:opacity-80 focus-visible:opacity-80"
              style={{ transform: `scaleX(${Math.max(Math.abs(r.value) / max, r.value ? 0.01 : 0)})`, background: r.color || 'var(--color-navy)' }}
            />
          </span>
          <span className="text-right font-bold tnum">{formatValue(r.value)}</span>
        </li>
      ))}
    </ul>
  )
}

export function TotalsRows({ rows }) {
  return (
    <dl className="grid divide-y divide-line border-y border-line">
      {rows.filter(Boolean).map(([label, value]) => (
        <div key={label} className="flex justify-between gap-3 px-1 py-2.5">
          <dt className="text-muted">{label}</dt>
          <dd className="font-bold tnum">{kes(value)}</dd>
        </div>
      ))}
    </dl>
  )
}

const pills = {
  paid: 'border-ok/35 bg-white text-ok', issued: 'border-blue/35 bg-white text-blue', unpaid: 'border-gold/40 bg-gold-bg text-warn', overdue: 'border-danger/35 bg-danger-bg text-danger',
  void: 'border-line bg-paper text-muted', ok: 'border-ok/35 bg-white text-ok', reorder: 'border-gold/40 bg-gold-bg text-warn', out: 'border-danger/35 bg-danger-bg text-danger',
  new: 'border-blue/35 bg-white text-blue', contacted: 'border-gold/40 bg-gold-bg text-warn', quoted: 'border-ok/35 bg-white text-ok', closed: 'border-line bg-paper text-muted',
  open: 'border-blue/35 bg-white text-blue', in_inspection: 'border-gold/40 bg-gold-bg text-warn', completed: 'border-ok/35 bg-white text-ok', restocked: 'border-ok/35 bg-white text-ok',
  written_off: 'border-danger/35 bg-danger-bg text-danger', cancelled: 'border-line bg-paper text-muted', pending: 'border-gold/40 bg-gold-bg text-warn',
  requested: 'border-blue/35 bg-white text-blue', proposal: 'border-blue/35 bg-white text-blue', design_rounds: 'border-blue/35 bg-white text-blue', approved: 'border-ok/35 bg-white text-ok',
  submitted: 'border-blue/35 bg-white text-blue', revision_requested: 'border-gold/40 bg-gold-bg text-warn', in_production: 'border-gold/40 bg-gold-bg text-warn', delivered: 'border-ok/35 bg-white text-ok',
  placed: 'border-blue/35 bg-white text-blue', confirmed: 'border-blue/35 bg-white text-blue', out_for_delivery: 'border-gold/40 bg-gold-bg text-warn',
}
const pillText = {
  ok: 'In stock', reorder: 'At reorder level', out: 'Out of stock', in_inspection: 'In inspection',
  restocked: 'Back in stock', written_off: 'Written off', design_rounds: 'Design rounds', in_production: 'In production',
  out_for_delivery: 'Out for delivery', revision_requested: 'Revision requested',
}

export function Pill({ status }) {
  return (
    <span className={`inline-flex items-center rounded-[var(--radius-control)] border px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.06em] whitespace-nowrap ${pills[status] || 'border-blue/35 bg-white text-blue'}`}>
      {pillText[status] || status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  )
}

export function Empty({ title, children, action }) {
  return (
    <div className="grid justify-items-start gap-2 rounded-[var(--radius-card)] border border-dashed border-navy/25 bg-white p-6">
      <h3 className="text-[17px]">{title}</h3>
      {children ? <p className="m-0 max-w-[60ch] text-muted">{children}</p> : null}
      {action}
    </div>
  )
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-control)] border border-danger/30 bg-danger-bg px-4 py-3 text-danger">
      <span>{error.message || String(error)}</span>
      {onRetry ? <Button variant="secondary" onClick={onRetry}>Try again</Button> : null}
    </div>
  )
}

export function Notice({ children, tone = 'ok' }) {
  const tones = { ok: 'border-ok/30 bg-ok-bg text-ok', warn: 'border-warn/30 bg-warn-bg text-warn', info: 'border-line bg-pale text-navy' }
  return <div role="status" className={`rounded-[var(--radius-control)] border px-4 py-3 ${tones[tone]}`}>{children}</div>
}

export function Loading() {
  return (
    <div className="flex min-h-32 items-center gap-3 text-muted" role="status">
      <Spinner /> Loading…
    </div>
  )
}

// Load data for a screen; returns [data, error, reload, setData].
export function useLoad(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null })
  const latest = useRef(0)
  const run = useCallback(() => {
    const n = ++latest.current
    setState((s) => ({ ...s, error: null }))
    loader()
      .then((data) => n === latest.current && setState({ data, error: null }))
      .catch((error) => n === latest.current && setState({ data: null, error }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { run() }, [run])
  return [state.data, state.error, run, (data) => setState({ data, error: null })]
}

export function Dialog({ open, title, onClose, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={onClose}
      className="m-auto w-[min(560px,calc(100vw-32px))] rounded-[var(--radius-card)] border border-line border-t-2 border-t-navy p-0 text-navy shadow-xl backdrop:bg-navy/50"
    >
      {open ? (
        <div className="grid gap-4 p-5">
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-[20px]">{title}</h2>
            <button type="button" onClick={onClose} className="-mr-2 -mt-1 grid size-11 place-items-center rounded-md text-muted hover:bg-pale" aria-label="Close">
              <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
            </button>
          </div>
          {children}
        </div>
      ) : null}
    </dialog>
  )
}

export function Table({ head, children, empty }) {
  return (
    <div className="overflow-x-auto rounded-[var(--radius-card)] border border-line bg-white">
      <table className="w-full min-w-[560px] border-collapse text-left text-[15px]">
        <thead>
          <tr className="border-b-2 border-navy bg-white text-navy">
            {head.map((h, i) => (
              <th key={i} className={`px-3 py-3 text-[11px] font-bold uppercase tracking-[0.09em] ${h.right ? 'text-right' : ''}`}>{h.label ?? h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="[&_td]:border-b [&_td]:border-line [&_td]:px-3 [&_td]:py-3 [&_tr:last-child_td]:border-b-0">{children}</tbody>
      </table>
      {empty}
    </div>
  )
}

// Public files (logo, photos) live under the app's base path, /dashboard/.
export const asset = (path) => import.meta.env.BASE_URL + path

export function dateText(value) {
  if (!value) return ''
  const d = new Date(value.length === 10 ? value + 'T00:00:00' : value)
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function todayIso() {
  const d = new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}
