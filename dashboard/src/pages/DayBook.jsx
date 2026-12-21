import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { kes } from '../lib/money'

function Bar({ value, max, color }) {
  const h = max > 0 ? Math.max(2, (value / max) * 100) : 0
  return <div className="flex-1 rounded-t-[3px]" style={{ height: `${h}%`, background: color }} />
}

export default function DayBook() {
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [picked, setPicked] = useState(null)
  const [book, error, reload] = useLoad(() => get(`/book/?month=${month}`), [month])
  const [activity, actError, actReload] = useLoad(() => (picked ? get(`/activity/?date=${picked}`) : Promise.resolve(null)), [picked])

  const days = book?.days || []
  const max = Math.max(1, ...days.map((d) => Math.max(d.collected, d.invoiced, d.expenses)))
  const monthLabel = new Date(month + '-01').toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })
  const pickedDay = days.find((d) => d.day === picked)

  return (
    <>
      <PageHeader title="Day book">{monthLabel}. Sales, money collected and expenses by day.</PageHeader>
      <div className="mb-5 grid max-w-xs gap-2">
        <Field label="Month">{(p) => <Input {...p} type="month" value={month} onChange={(e) => { setMonth(e.target.value); setPicked(null) }} />}</Field>
      </div>
      <ErrorBox error={error || actError} onRetry={error ? reload : actReload} />
      {!book && !error ? <Loading /> : null}
      {book ? (
        <div className="grid gap-6">
          <Card className="grid gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[18px]">By day</h2>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-muted">
                <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-navy" /> Collected</span>
                <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-blue" /> Invoiced</span>
                <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-warn" /> Expenses</span>
              </div>
            </div>
            <div className="flex items-end gap-1 h-44">
              {days.map((d) => {
                const on = picked === d.day
                return (
                  <button key={d.day} type="button" onClick={() => setPicked(d.day)} aria-pressed={on} aria-label={`${d.day}: collected ${kes(d.collected)}, invoiced ${kes(d.invoiced)}, expenses ${kes(d.expenses)}`} className={`flex h-full flex-1 flex-col items-stretch justify-end gap-[2px] rounded-t-md px-[1px] ${on ? 'bg-paper' : 'hover:bg-paper/70'}`}>
                    <Bar value={d.collected} max={max} color="var(--color-navy)" />
                    <Bar value={d.invoiced} max={max} color="var(--color-blue)" />
                    <Bar value={d.expenses} max={max} color="var(--color-warn)" />
                  </button>
                )
              })}
            </div>
            <div className="flex flex-wrap gap-x-1 gap-y-1 text-[10px] text-muted">
              {days.map((d) => {
                const on = picked === d.day
                const dayNum = new Date(d.day + 'T00:00:00').getDate()
                return (
                  <button key={d.day} type="button" onClick={() => setPicked(d.day)} className={`w-5 text-center font-bold ${on ? 'text-navy' : ''}`}>
                    {dayNum}
                  </button>
                )
              })}
            </div>
            {pickedDay ? (
              <div className="grid grid-cols-3 gap-2 rounded-[var(--radius-control)] bg-paper p-3 text-sm">
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Collected</div><div className="font-bold tnum">{kes(pickedDay.collected)}</div></div>
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Invoiced</div><div className="font-bold tnum">{kes(pickedDay.invoiced)}</div></div>
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Expenses</div><div className="font-bold tnum">{kes(pickedDay.expenses)}</div></div>
              </div>
            ) : <p className="m-0 text-sm text-muted">Tap a day to see its full records.</p>}
          </Card>

          <div className="grid gap-2">
            <h2 className="text-[18px]">Days</h2>
            <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-card)] border border-line bg-white">
              {days.map((d) => (
                <li key={d.day}>
                  <button type="button" onClick={() => setPicked(d.day)} className="grid w-full grid-cols-[1fr_auto] items-center gap-x-3 px-5 py-3 text-left hover:bg-paper">
                    <span className="min-w-0">
                      <span className="block font-bold">{new Date(d.day + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })}</span>
                      <span className="block text-sm text-muted">Collected {kes(d.collected)} · Invoiced {kes(d.invoiced)} · Expenses {kes(d.expenses)}</span>
                    </span>
                    <span className="font-bold tnum">{kes(d.collected)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          {picked && activity ? (
            <Card className="grid gap-3">
              <h2 className="text-[18px]">Records for {new Date(picked + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</h2>
              <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Collected</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.collected)}</div></div>
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Invoiced</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.invoiced)}</div></div>
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Expenses</div><div className="font-display text-[18px] font-bold tnum">{kes(activity.expenses)}</div></div>
                <div><div className="text-[11px] uppercase tracking-[0.08em] text-muted">Profit</div><div className={`font-display text-[18px] font-bold tnum ${activity.profit < 0 ? 'text-danger' : ''}`}>{kes(activity.profit)}</div></div>
              </div>
              {activity.events.length ? (
                <ul className="divide-y divide-line">
                  {activity.events.map((e, i) => (
                    <li key={i} className="grid grid-cols-[auto_1fr_auto] items-center gap-3 py-2">
                      <span className="text-sm text-muted tnum">{new Date(e.at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}</span>
                      <span className="min-w-0">
                        <span className="block font-bold">{e.title}</span>
                        <span className="block text-sm text-muted">{e.detail}</span>
                      </span>
                      <span className={`font-bold tnum ${e.amount < 0 ? 'text-danger' : ''}`}>{kes(e.amount)}</span>
                    </li>
                  ))}
                </ul>
              ) : <Empty title="No records that day" />}
            </Card>
          ) : null}
        </div>
      ) : null}
    </>
  )
}