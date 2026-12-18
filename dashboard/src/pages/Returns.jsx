import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefundDueTable } from '../components/RefundDue'
import { Button, Card, Choice, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Pill, Select, TextArea, dateText, todayIso, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { can } from '../lib/permissions'

const CAUSES = [
  ['company_fault', 'Company fault'],
  ['transit_damage', 'Transit damage'],
  ['manufacturing_defect', 'Manufacturing defect'],
  ['wrong_item', 'Wrong item'],
  ['customer_damage', 'Customer damage'],
  ['other', 'Other'],
]

function InspectForm({ line, onDone }) {
  const [outcome, setOutcome] = useState('passed')
  const [cause, setCause] = useState('company_fault')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/return-lines/${line.id}/inspect/`, { outcome, cause, note })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="mt-3 grid gap-3 rounded-[var(--radius-control)] border border-line bg-paper p-3" onSubmit={submit}>
      <ErrorBox error={error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5">
          <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Outcome</span>
          <Choice label="Outcome" value={outcome} onChange={setOutcome} options={[{ value: 'passed', label: 'Passed: back to stock' }, { value: 'faulty', label: 'Faulty: write off' }]} />
        </div>
        <Field label="Cause">
          {(p) => (
            <Select {...p} value={cause} onChange={(e) => setCause(e.target.value)}>
              {CAUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          )}
        </Field>
      </div>
      <Field label="Note" optional hint="What the inspector saw.">
        {(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} />}
      </Field>
      <div><Button type="submit" loading={busy}>Save inspection</Button></div>
    </form>
  )
}

function CaseCard({ item, customers, products, onChanged }) {
  const [inspecting, setInspecting] = useState(null)
  const customer = customers.find((c) => c.id === item.customer)
  return (
    <Card className="grid gap-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-[18px]">{item.number}</h3>
          <div className="text-sm text-muted">
            {customer ? customer.name : `Customer #${item.customer}`}. Invoice{' '}
            <Link to={`/documents/${item.invoice}`} className="font-bold text-blue underline">open</Link>. Delivered {dateText(item.delivered_at)}, reported {dateText(item.reported_at)}.
          </div>
          {item.reason ? <p className="mb-0 mt-1">Reason: {item.reason}</p> : null}
        </div>
        <Pill status={item.status} />
      </div>
      <ul className="m-0 grid list-none gap-2 p-0">
        {item.lines.map((line) => {
          const product = products.find((p) => p.id === line.product)
          return (
            <li key={line.id} className="grid gap-1 rounded-[var(--radius-control)] border border-line px-3 py-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold">{product ? product.name : `Product #${line.product}`} x {line.quantity}</span>
                <span className="flex items-center gap-2">
                  <Pill status={line.status} />
                  {line.status === 'in_inspection' ? (
                    <Button variant="secondary" onClick={() => setInspecting(inspecting === line.id ? null : line.id)}>
                      {inspecting === line.id ? 'Close' : 'Inspect'}
                    </Button>
                  ) : null}
                </span>
              </div>
              {inspecting === line.id ? <InspectForm line={line} onDone={() => { setInspecting(null); onChanged() }} /> : null}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

export default function Returns() {
  const { me } = useAuth()
  const canRefund = can(me, 'refund.approve')
  const [list, error, reload] = useLoad(() => get('/return-cases/'))
  const [dashboard, dashError, reloadDashboard] = useLoad(
    () => (canRefund ? get('/dashboard/') : Promise.resolve(null)),
    [canRefund],
  )
  const [customers] = useLoad(() => get('/customers/'))
  const [products] = useLoad(() => get('/products/'))
  const [invoices, invError] = useLoad(() => get('/documents/?type=INV'))
  const [invoiceId, setInvoiceId] = useState('')
  const [lines, setLines] = useState([])
  const [qty, setQty] = useState({})
  const [reason, setReason] = useState('')
  const [deliveredAt, setDeliveredAt] = useState(todayIso())
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)

  useEffect(() => {
    if (!invoiceId) { setLines([]); setQty({}); return undefined }
    let live = true
    get(`/documents/${invoiceId}/`)
      .then((d) => {
        if (!live) return
        const rows = (d.lines || []).filter((ln) => ln.product_id)
        setLines(rows)
        setQty(Object.fromEntries(rows.map((ln) => [ln.product_id, ''])))
      })
      .catch(() => { if (live) { setLines([]); setQty({}) } })
    return () => { live = false }
  }, [invoiceId])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setSaveError(null)
    setSaved(null)
    try {
      const items = lines
        .filter((ln) => Number(qty[ln.product_id]) > 0)
        .map((ln) => ({ product_id: ln.product_id, qty: Number(qty[ln.product_id]) }))
      const created = await post('/return-cases/', {
        invoice: Number(invoiceId),
        delivered_at: deliveredAt,
        reason,
        items,
      })
      setSaved(`Return case ${created.number} created.`)
      setInvoiceId('')
      setLines([])
      setQty({})
      setReason('')
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const canSubmit = invoiceId && lines.some((ln) => Number(qty[ln.product_id]) > 0)

  return (
    <>
      <PageHeader title="Returns">Report a customer return within 3 days of delivery, then inspect the goods.</PageHeader>
      <ErrorBox error={error || invError} onRetry={error ? reload : undefined} />

      <Card className="mb-6">
        <h2 className="mb-4 text-[18px]">New return case</h2>
        <ErrorBox error={saveError} />
        {saved ? <div className="mb-4"><Notice>{saved}</Notice></div> : null}
        <form className="grid gap-4" onSubmit={submit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Invoice" hint="Only invoices with delivered goods can be returned.">
              {(p) => (
                <Select {...p} value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} required>
                  <option value="">Choose an invoice</option>
                  {(invoices || []).filter((d) => !d.void).map((d) => (
                    <option key={d.id} value={d.id}>{d.number}: {d.customer.name}, {dateText(d.issued_on)}</option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Delivered on" hint="The 3-day return window starts here.">
              {(p) => <Input {...p} type="date" value={deliveredAt} onChange={(e) => setDeliveredAt(e.target.value)} />}
            </Field>
          </div>
          {lines.length ? (
            <div className="grid gap-2">
              <div className="font-bold">Items to return</div>
              {lines.map((ln) => (
                <div key={ln.product_id} className="grid items-center gap-3 rounded-[var(--radius-control)] border border-line px-3 py-2 sm:grid-cols-[minmax(0,1fr)_140px]">
                  <span>{ln.description} <span className="text-sm text-muted">(sold {ln.qty})</span></span>
                  <Field label="Return quantity">
                    {(p) => (
                      <Input
                        {...p}
                        value={qty[ln.product_id] ?? ''}
                        inputMode="numeric"
                        onChange={(e) => setQty({ ...qty, [ln.product_id]: e.target.value.replace(/[^0-9]/g, '') })}
                      />
                    )}
                  </Field>
                </div>
              ))}
            </div>
          ) : invoiceId ? <p className="m-0 text-sm text-muted">This invoice has no product lines to return.</p> : null}
          <Field label="Reason" optional>
            {(p) => <TextArea {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} />}
          </Field>
          <div><Button type="submit" loading={busy} disabled={!canSubmit}>Create return case</Button></div>
        </form>
      </Card>

      {canRefund ? (
        <Card className="mb-6 grid gap-3">
          <div>
            <h2 className="text-[18px]">Refunds due</h2>
            <p className="m-0 text-sm text-muted">Paid cancelled orders waiting for a refund. The 24-hour deadline starts at cancellation.</p>
          </div>
          <ErrorBox error={dashError} onRetry={dashError ? reloadDashboard : undefined} />
          {!dashboard && !dashError ? <Loading /> : null}
          {dashboard && !dashboard.refund_due.length ? <Empty title="Nothing to refund">No cancelled paid order is waiting for a refund.</Empty> : null}
          {dashboard?.refund_due.length ? (
            <RefundDueTable rows={dashboard.refund_due} canRefund onChanged={reloadDashboard} />
          ) : null}
        </Card>
      ) : null}

      {!list && !error ? <Loading /> : null}
      {list && !list.length ? <Empty title="No return cases yet">Create one above when a customer reports a problem within 3 days.</Empty> : null}
      <div className="grid gap-4">
        {(list || []).map((item) => (
          <CaseCard
            key={item.id}
            item={item}
            customers={customers || []}
            products={products || []}
            onChanged={reload}
          />
        ))}
      </div>
    </>
  )
}
