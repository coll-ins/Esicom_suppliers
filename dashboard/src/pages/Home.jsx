import { Link } from 'react-router-dom'
import { ButtonLink, Card, ErrorBox, Loading, PageHeader, Pill, dateText, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'

const METHOD = { mpesa: 'M-Pesa', cash: 'Cash', bank: 'Bank' }

function Stat({ label, value, sub, to }) {
  const body = (
    <span className="flex h-full flex-col justify-between gap-2">
      <span className="text-[13px] leading-tight text-muted sm:text-[15px]">{label}</span>
      <span>
        <span className="block font-display text-[17px] font-bold leading-tight tnum sm:text-[26px]">{value}</span>
        {sub ? <span className="mt-1 block text-[11px] leading-snug text-muted sm:text-sm">{sub}</span> : null}
      </span>
    </span>
  )
  const cls = 'block aspect-square rounded-[var(--radius-card)] border border-line bg-white p-3 sm:p-5'
  return to ? (
    <Link to={to} className={`${cls} transition-colors duration-150 hover:border-blue`}>{body}</Link>
  ) : (
    <div className={cls}>{body}</div>
  )
}

function Trend({ days }) {
  const hasData = days.some((d) => d.collected || d.invoiced)
  const max = Math.max(1, ...days.map((d) => Math.max(d.collected, d.invoiced)))
  const collected = days.reduce((s, d) => s + d.collected, 0)
  const invoiced = days.reduce((s, d) => s + d.invoiced, 0)
  const dayName = (iso) =>
    new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
  const height = (value) => (value > 0 ? `${Math.max((value / max) * 100, 2)}%` : '0%')
  return (
    <Card className="p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 className="text-[18px]">Business trend</h2>
        <span className="text-sm text-muted">Last {days.length} days</span>
      </div>
      {hasData ? (
        <div className="mt-3 grid gap-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted">
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-navy" aria-hidden="true" /> Money collected</span>
            <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-blue" aria-hidden="true" /> Invoiced</span>
          </div>
          <div>
            <div
              className="flex h-36 items-end gap-1 border-b border-line sm:gap-1.5"
              role="img"
              aria-label={`Money collected and invoiced for each of the last ${days.length} days`}
            >
              {days.map((d) => (
                <div
                  key={d.day}
                  className="flex h-full flex-1 items-end gap-[2px]"
                  title={`${dayName(d.day)}: collected ${kes(d.collected)}, invoiced ${kes(d.invoiced)}`}
                >
                  <span className="flex-1 rounded-t-[2px] bg-navy" style={{ height: height(d.collected) }} />
                  <span className="flex-1 rounded-t-[2px] bg-blue" style={{ height: height(d.invoiced) }} />
                </div>
              ))}
            </div>
            <div className="mt-1 flex gap-1 sm:gap-1.5" aria-hidden="true">
              {days.map((d) => (
                <span key={d.day} className="flex-1 text-center text-[10px] text-muted tnum">{Number(d.day.slice(8))}</span>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
            <span><span className="text-muted">Collected</span> <b className="tnum">{kes(collected)}</b></span>
            <span><span className="text-muted">Invoiced</span> <b className="tnum">{kes(invoiced)}</b></span>
          </div>
        </div>
      ) : (
        <p className="mb-0 mt-2 text-muted">No sales or payments in the last {days.length} days.</p>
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

          <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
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
            <Stat label="Owed by customers" value={kes(data.owed)} sub={`${data.overdue_count} overdue ${data.overdue_count === 1 ? 'invoice' : 'invoices'}`} to="/documents?type=INV&status=overdue" />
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
