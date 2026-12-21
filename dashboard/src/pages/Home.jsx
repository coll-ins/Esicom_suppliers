import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ButtonLink, Card, ErrorBox, Loading, PageHeader, Pill, Stat, dateText, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'

const METHOD = { mpesa: 'M-Pesa', cash: 'Cash', bank: 'Bank' }

function shortKes(value) {
  if (value >= 1000000) return `${(value / 1000000).toFixed(value >= 10000000 ? 0 : 1).replace(/\.0$/, '')}M`
  if (value >= 1000) return `${(value / 1000).toFixed(value >= 10000 ? 0 : 1).replace(/\.0$/, '')}k`
  return String(Math.round(value))
}

// Round the top of the chart axis up to a round number, so the grid lines read well.
function niceMax(value) {
  if (value <= 0) return 1
  const mag = 10 ** Math.floor(Math.log10(value))
  const n = value / mag
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10
  return step * mag
}

const dayName = (iso) =>
  new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })

function Trend({ days }) {
  const hasData = days.some((d) => d.collected > 0 || d.invoiced > 0)
  const [picked, setPicked] = useState(() => {
    const lastWithData = [...days].reverse().find((d) => d.collected > 0 || d.invoiced > 0)
    return (lastWithData || days[days.length - 1])?.day
  })
  const selected = days.find((d) => d.day === picked) || days[days.length - 1]
  const peak = Math.max(1, ...days.map((d) => Math.max(d.collected, d.invoiced)))
  const top = niceMax(peak)
  const height = (value) => (value > 0 ? `${(value / top) * 100}%` : '0%')
  const collected = days.reduce((s, d) => s + d.collected, 0)
  const invoiced = days.reduce((s, d) => s + d.invoiced, 0)
  const best = days.reduce((b, d) => (Math.max(d.collected, d.invoiced) > Math.max(b.collected, b.invoiced) ? d : b), days[0])

  return (
    <Card className="p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div>
          <h2 className="text-[18px]">Business trend</h2>
          <p className="mb-0 mt-0.5 text-sm text-muted">Money collected and invoiced each day. Tap a day to see its amounts.</p>
        </div>
        <span className="rounded-full border border-line px-2.5 py-1 text-xs font-bold text-muted">Last {days.length} days</span>
      </div>
      {hasData ? (
        <div className="mt-4 grid gap-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-navy" aria-hidden="true" /> Money collected</span>
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-blue" aria-hidden="true" /> Invoiced</span>
            <span className="ml-auto">Amounts in KES</span>
          </div>

          <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2">
            <div className="flex h-40 flex-col justify-between text-right text-[10px] leading-none text-muted tnum" aria-hidden="true">
              <span>{shortKes(top)}</span>
              <span>{shortKes(top / 2)}</span>
              <span>0</span>
            </div>
            <div>
              <div className="relative">
                <div className="pointer-events-none absolute inset-0 flex flex-col justify-between" aria-hidden="true">
                  <span className="border-t border-line" />
                  <span className="border-t border-dashed border-line" />
                  <span className="border-t border-navy/25" />
                </div>
                <div className="relative flex h-40 items-end gap-1 sm:gap-1.5" role="group" aria-label={`Daily money collected and invoiced for the last ${days.length} days. Tap a day for its amounts.`}>
                  {days.map((d) => {
                    const on = selected.day === d.day
                    return (
                      <button
                        key={d.day}
                        type="button"
                        onClick={() => setPicked(d.day)}
                        aria-pressed={on}
                        aria-label={`${dayName(d.day)}: collected ${kes(d.collected)}, invoiced ${kes(d.invoiced)}`}
                        className={`flex h-full flex-1 cursor-pointer items-end gap-[2px] rounded-t-md px-[1px] transition-colors sm:gap-1 ${on ? 'bg-paper' : 'hover:bg-paper/70'}`}
                      >
                        <span className="flex-1 rounded-t-[3px] bg-navy" style={{ height: height(d.collected) }} />
                        <span className="flex-1 rounded-t-[3px] bg-blue" style={{ height: height(d.invoiced) }} />
                      </button>
                    )
                  })}
                </div>
              </div>
              <div className="mt-1 flex gap-1 sm:gap-1.5" aria-hidden="true">
                {days.map((d) => (
                  <span key={d.day} className={`flex-1 text-center text-[10px] tnum ${selected.day === d.day ? 'font-bold text-navy' : 'text-muted'}`}>{Number(d.day.slice(8))}</span>
                ))}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-[var(--radius-control)] bg-paper px-3 py-2 text-sm">
            <span className="font-bold">{dayName(selected.day)}</span>
            <span className="flex flex-wrap gap-x-3 gap-y-1 tnum">
              <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-navy" aria-hidden="true" /><span className="text-muted">Collected</span> <b>{kes(selected.collected)}</b></span>
              <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-blue" aria-hidden="true" /><span className="text-muted">Invoiced</span> <b>{kes(selected.invoiced)}</b></span>
            </span>
          </div>

          <dl className="m-0 grid grid-cols-2 gap-3 border-t border-line pt-3 text-sm">
            <div>
              <dt className="text-[11px] uppercase tracking-[0.08em] text-muted">Collected ({days.length} days)</dt>
              <dd className="m-0 font-display text-[18px] font-bold tnum">{kes(collected)}</dd>
            </div>
            <div>
              <dt className="text-[11px] uppercase tracking-[0.08em] text-muted">Invoiced ({days.length} days)</dt>
              <dd className="m-0 font-display text-[18px] font-bold tnum">{kes(invoiced)}</dd>
            </div>
          </dl>
          <p className="mb-0 text-xs text-muted">
            Best day: {dayName(best.day)} ({kes(Math.max(best.collected, best.invoiced))} {best.invoiced >= best.collected ? 'invoiced' : 'collected'}).
          </p>
        </div>
      ) : (
        <p className="mb-0 mt-3 text-muted">No sales or payments in the last {days.length} days.</p>
      )}
    </Card>
  )
}

export default function Home() {
  const [data, error, reload] = useLoad(() => get('/home/'))
  const today = new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <>
      <PageHeader title="Today" actions={<ButtonLink to="/sell" variant="primary">Record a sale</ButtonLink>}>{today}</PageHeader>
      <div className="no-print mb-6 flex flex-wrap gap-2">
        <ButtonLink to="/payments">Take a payment</ButtonLink>
        <ButtonLink to="/stock">Add stock</ButtonLink>
        <ButtonLink to="/expenses">Record an expense</ButtonLink>
        <ButtonLink to="/quotations/new">New quotation</ButtonLink>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      {!data && !error ? <Loading /> : null}
      {data ? (
        <div className="grid gap-6">
          {data.alerts.length ? (
            <div className="grid gap-2">
              {data.alerts.map((a) => (
                <div key={a.id} role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-control)] border border-warn/30 bg-warn-bg px-4 py-3 text-warn">
                  <span>{a.message}</span>
                  <button type="button" className="min-h-11 rounded-md px-3 font-bold hover:bg-white/60" onClick={() => post(`/alerts/${a.id}/resolve/`).then(reload)}>
                    Mark as seen
                  </button>
                </div>
              ))}
            </div>
          ) : null}

          <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
            <Stat
              label="Money collected today"
              value={kes(data.cash_collected)}
              sub={[
                ...Object.entries(data.collected_by_method).map(([m, v]) => `${METHOD[m] || m} ${kes(v)}`),
                data.refunds_today ? `less refunds ${kes(data.refunds_today)}` : '',
              ].filter(Boolean).join(', ') || 'Nothing yet today'}
              to="/payments"
            />
            <Stat label="Invoiced today" value={kes(data.invoiced)} to="/documents?type=INV" />
            <Stat label="Owed by customers" value={kes(data.owed)} sub={`${data.overdue_count} overdue ${data.overdue_count === 1 ? 'invoice' : 'invoices'}`} tone={data.overdue_count ? 'danger' : undefined} to="/documents?type=INV&status=overdue" />
            <Stat label="Items to reorder" value={data.reorder_count} sub="At or below reorder level" to="/buy-list" />
          </div>

          {data.trend?.length ? <Trend days={data.trend} /> : null}

          {data.new_leads ? (
            <Link to="/leads" className="flex items-center justify-between gap-3 rounded-[var(--radius-card)] border border-line bg-white p-4 hover:border-blue">
              <span><b>{data.new_leads}</b> new quote {data.new_leads === 1 ? 'request' : 'requests'} from the website</span>
              <span className="font-bold text-blue">Open leads</span>
            </Link>
          ) : null}

          <Card className="p-0">
            <div className="flex items-center justify-between px-5 pt-4">
              <h2 className="text-[18px]">Latest documents</h2>
              <Link to="/documents" className="min-h-11 content-center font-bold text-blue">See all</Link>
            </div>
            {data.recent.length ? (
              <ul className="divide-y divide-line">
                {data.recent.map((d) => (
                  <li key={d.id}>
                    <Link to={`/documents/${d.id}`} className="grid grid-cols-[1fr_auto] items-center gap-x-3 px-5 py-3 hover:bg-paper">
                      <span className="min-w-0">
                        <span className="block font-bold">{d.number}</span>
                        <span className="block truncate text-sm text-muted">{d.customer.name}, {dateText(d.issued_on)}</span>
                      </span>
                      <span className="grid justify-items-end gap-1">
                        <span className="font-bold tnum">{kes(d.total)}</span>
                        <Pill status={d.status} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 pb-5 text-muted">No documents yet. Record your first sale to create an invoice.</p>
            )}
          </Card>
        </div>
      ) : null}
    </>
  )
}
