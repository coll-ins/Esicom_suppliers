import { useParams, Link } from 'react-router-dom'
import { Card, Empty, ErrorBox, Loading, PageHeader, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { kes } from '../lib/money'

export default function DayBookDetail() {
  const { date } = useParams()
  const [activity, error, reload] = useLoad(() => get(`/activity/?date=${date}`), [date])

  const dayLabel = date ? new Date(date + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : ''

  return (
    <>
      <PageHeader title="Day book">
        <Link to="/day-book" className="text-sm text-muted hover:underline">Back to month</Link>
      </PageHeader>
      <h2 className="mb-3 text-[18px]">{dayLabel}</h2>
      <ErrorBox error={error} onRetry={reload} />
      {!activity && !error ? <Loading /> : null}
      {activity ? (
        <div className="grid gap-4">
          <Card className="grid gap-3 sm:grid-cols-4">
            <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Collected</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.collected)}</div></div>
            <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Invoiced</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.invoiced)}</div></div>
            <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Expenses</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.expenses)}</div></div>
            <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Profit</div><div className={`font-display text-[18px] font-bold tnum ${activity.profit < 0 ? 'text-danger' : ''}`}>{kes(activity.profit)}</div></div>
          </Card>

          {activity.events.length ? (
            <Card className="grid gap-3">
              <h3 className="text-[16px]">Records</h3>
              <ul className="divide-y divide-line">
                {activity.events.map((e, i) => (
                  <li key={i} className="grid gap-2 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm text-muted tnum">{new Date(e.at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}</span>
                      <span className={`font-bold tnum ${e.amount < 0 ? 'text-danger' : ''}`}>{kes(e.amount)}</span>
                    </div>
                    <div className="font-bold">{e.title}</div>
                    {e.detail ? <div className="text-sm text-muted">{e.detail}</div> : null}
                    {e.reference ? <div className="text-sm text-muted">Reference: {e.reference}</div> : null}
                    {e.lines && e.lines.length ? (
                      <ul className="m-0 grid list-none gap-1 pl-0 text-sm">
                        {e.lines.map((ln, j) => (
                          <li key={j} className="flex flex-wrap justify-between gap-2 border-t border-line pt-1">
                            <span>{ln.description} x {ln.qty} @ {kes(ln.unit_price)}</span>
                            <span className="tnum">{kes(ln.amount)}</span>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </li>
                ))}
              </ul>
            </Card>
          ) : <Empty title="No records that day" />}
        </div>
      ) : null}
    </>
  )
}