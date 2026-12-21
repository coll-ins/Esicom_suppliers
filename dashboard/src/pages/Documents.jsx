import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ButtonLink, Card, Empty, ErrorBox, Field, Input, Loading, PageHeader, Pill, Select, dateText, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { kes } from '../lib/money'

export default function Documents() {
  const [params, setParams] = useSearchParams()
  const f = Object.fromEntries(params)
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
  const [docs, error, reload] = useLoad(() => get(`/documents/?${qs}`), [qs])
  const [showFilters, setShowFilters] = useState(false)
  const set = (k) => (e) => {
    const next = { ...f, [k]: e.target.value }
    if (!next[k]) delete next[k]
    setParams(next, { replace: true })
  }
  const clearFilters = () => setParams({}, { replace: true })

  const hasFilters = !!(f.q || f.type || f.status || f.from || f.to)

  return (
    <>
      <PageHeader title="Documents" actions={<><ButtonLink to="/quotations/new">New quotation</ButtonLink><ButtonLink to="/sell" variant="primary">Record a sale</ButtonLink></>} />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setShowFilters((s) => !s)}
          className="min-h-11 rounded-[var(--radius-control)] border border-navy/25 bg-white px-4 text-[15px] font-bold text-navy"
        >
          {showFilters ? 'Hide filters' : 'Filters'}
          {hasFilters ? ' (on)' : ''}
        </button>
        {hasFilters ? (
          <button type="button" onClick={clearFilters} className="min-h-11 rounded-[var(--radius-control)] border border-navy/25 bg-white px-4 text-[15px] font-bold text-navy">
            Clear
          </button>
        ) : null}
      </div>
      {showFilters ? (
        <Card className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Search" hint="Number or customer.">
            {(p) => <Input {...p} type="search" value={f.q || ''} onChange={set('q')} />}
          </Field>
          <Field label="Type">
            {(p) => (
              <Select {...p} value={f.type || ''} onChange={set('type')}>
                <option value="">All types</option>
                <option value="INV">Invoices</option>
                <option value="RCP">Receipts</option>
                <option value="QTN">Quotations</option>
                <option value="CN">Credit notes</option>
              </Select>
            )}
          </Field>
          <Field label="Status">
            {(p) => (
              <Select {...p} value={f.status || ''} onChange={set('status')}>
                <option value="">Any status</option>
                <option value="unpaid">Unpaid</option>
                <option value="overdue">Overdue</option>
                <option value="paid">Paid</option>
                <option value="void">Void</option>
              </Select>
            )}
          </Field>
          <Field label="From">{(p) => <Input {...p} type="date" value={f.from || ''} onChange={set('from')} />}</Field>
          <Field label="To">{(p) => <Input {...p} type="date" value={f.to || ''} onChange={set('to')} />}</Field>
        </Card>
      ) : null}
      <ErrorBox error={error} onRetry={reload} />
      {!docs && !error ? <Loading /> : null}
      {docs && !docs.length ? <Empty title="No documents match">Change the filters, or record a sale to create an invoice.</Empty> : null}
      {docs?.length ? (
        <ul className="grid gap-3">
          {docs.map((d) => (
            <li key={d.id}>
              <Link to={`/documents/${d.id}`} className="brackets block rounded-[var(--radius-card)] border border-line bg-white px-4 py-3 transition-colors duration-150 hover:border-blue hover:bg-paper">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="ul-draw font-bold">{d.number}</span>
                  <Pill status={d.status} />
                </div>
                <div className="mt-1 text-sm text-muted">{d.customer.name} · {dateText(d.issued_on)}</div>
                <div className="mt-1 text-right font-bold tnum">
                  {kes(d.total)}
                  {d.type === 'INV' && d.balance > 0 && d.balance !== d.total ? <span className="block text-sm font-normal text-muted">{kes(d.balance)} left</span> : null}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {docs?.length === 300 ? <p className="text-sm text-muted">Showing the latest 300. Use the filters to narrow down.</p> : null}
    </>
  )
}
