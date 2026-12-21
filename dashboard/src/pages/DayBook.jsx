import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { kes } from '../lib/money'

export default function DayBook() {
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [book, error, reload] = useLoad(() => get(`/book/?month=${month}`), [month])

  const days = book?.days || []
  const monthLabel = new Date(month + '-01').toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })
  const firstDay = days.length ? new Date(days[0].day + 'T00:00:00').getDay() : 0
  // Monday-first offset
  const offset = (firstDay + 6) % 7

  return (
    <>
      <PageHeader title="Day book">{monthLabel}. Sales, money collected and expenses by day.</PageHeader>
      <div className="mb-5 grid max-w-xs gap-2">
        <Field label="Month">{(p) => <Input {...p} type="month" value={month} onChange={(e) => setMonth(e.target.value)} />}</Field>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      {!book && !error ? <Loading /> : null}
      {book ? (
        <Card className="grid gap-3">
          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-bold uppercase tracking-[0.08em] text-muted">
            {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d) => <div key={d}>{d}</div>)}
          </div>
          <div className="grid grid-cols-7 gap-1">
            {Array.from({ length: offset }).map((_, i) => <div key={`blank-${i}`} />)}
            {days.map((d) => {
              const dayNum = new Date(d.day + 'T00:00:00').getDate()
              return (
                <Link
                  key={d.day}
                  to={`/day-book/${d.day}`}
                  className="grid min-h-[72px] gap-1 rounded-[var(--radius-control)] border border-line bg-white p-1.5 text-left hover:bg-paper"
                >
                  <span className="font-bold">{dayNum}</span>
                  <span className="text-[10px] text-muted">Collected {kes(d.collected)}</span>
                  <span className="text-[10px] text-muted">Invoiced {kes(d.invoiced)}</span>
                  <span className="text-[10px] text-muted">Expenses {kes(d.expenses)}</span>
                </Link>
              )
            })}
          </div>
          <p className="m-0 text-sm text-muted">Tap a day to see its full records.</p>
        </Card>
      ) : null}
    </>
  )
}