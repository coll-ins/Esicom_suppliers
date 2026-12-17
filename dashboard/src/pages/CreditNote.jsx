import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { BackLink, Band, Button, Card, Choice, ErrorBox, Field, Input, Loading, Notice, PageHeader, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { kes, saleTotals } from '../lib/money'
import { textError, wholeKes, wholeQty } from '../lib/validate'

// Credit part or all of an invoice: pick lines and quantities, optionally put stock back.
export default function CreditNote() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { me } = useAuth()
  const [doc, error, reload] = useLoad(() => get(`/documents/${id}/`), [id])
  const [rows, setRows] = useState(null)
  const [extra, setExtra] = useState({ description: '', amount: '', invoiceLineId: '' })
  const [reason, setReason] = useState('')
  const [overpay, setOverpay] = useState('refund')
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [errors, setErrors] = useState({})

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!doc) return <Loading />
  const lines = rows || doc.lines.map((l) => ({ ...l, credit: '0', return_disposition: 'none' }))

  const items = []
  for (const l of lines) {
    const q = wholeQty(l.credit, 'Quantity', { min: 0 }).value
    if (q) {
      items.push({
        invoice_line_id: l.id,
        mode: 'line',
        qty: q,
        return_disposition: l.return_disposition,
      })
    }
  }
  const extraAmt = wholeKes(extra.amount, 'Amount', { min: 1 }).value
  const discountLine = doc.lines.find((l) => String(l.id) === extra.invoiceLineId)
  if (extraAmt && discountLine) {
    items.push({
      invoice_line_id: discountLine.id,
      mode: 'discount',
      description: extra.description || 'Discount',
      amount: extraAmt,
    })
  }
  const totalLines = lines.flatMap((l) => {
    const qty = wholeQty(l.credit, 'Quantity', { min: 0 }).value
    return qty ? [{
      qty,
      unitPrice: l.unit_price,
      taxTreatment: l.tax_treatment,
      taxRate: l.tax_rate,
      applyVat: l.apply_vat,
      priceIncludesVat: l.price_includes_vat,
    }] : []
  })
  if (extraAmt && discountLine) {
    totalLines.push({
      qty: 1,
      unitPrice: extraAmt,
      taxTreatment: discountLine.tax_treatment,
      taxRate: discountLine.tax_rate,
      applyVat: discountLine.apply_vat,
      priceIncludesVat: discountLine.price_includes_vat,
    })
  }
  const totals = saleTotals(totalLines, doc.vat_percent)
  const excessCredit = Math.max(totals.total - doc.balance, 0)

  const save = async () => {
    const e = {}
    const r = textError(reason, 'Reason', { min: 3, max: 200 })
    if (r) e.reason = r
    if (!items.length) e.items = 'Enter a quantity to credit on at least one line, or an amount.'
    lines.forEach((l, i) => {
      const q = wholeQty(l.credit, 'Quantity', { min: 0 })
      if (q.error) e[`q${i}`] = q.error
      else if (q.value > l.qty) e[`q${i}`] = `At most ${l.qty}.`
    })
    if (extra.amount && wholeKes(extra.amount, 'Amount', { min: 1 }).error) e.extra = wholeKes(extra.amount, 'Amount', { min: 1 }).error
    if (extraAmt && !discountLine) e.discountLine = 'Choose the original invoice line this discount relates to.'
    setErrors(e)
    if (Object.keys(e).length) return
    setBusy(true)
    setSaveError(null)
    try {
      const cn = await post(`/documents/${doc.id}/credit-note/`, {
        items,
        reason,
        overpay: me.role === 'owner' ? overpay : 'credit',
      })
      navigate(`/documents/${cn.id}`, { replace: true })
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const setRow = (i, patch) => setRows(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))

  return (
    <>
      <PageHeader back={<BackLink to={`/documents/${doc.id}`} label={doc.number} />} title={`Credit note for ${doc.number}`}>
        Use this to correct an issued invoice: returned goods, wrong price, or a discount. The invoice itself never changes.
      </PageHeader>
      <ErrorBox error={saveError} />
      <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        <Card className="grid gap-4">
          <h2 className="text-[18px]">What are you crediting?</h2>
          {errors.items ? <p className="m-0 text-danger">{errors.items}</p> : null}
          {lines.map((l, i) => (
            <div key={i} className="grid gap-3 rounded-[var(--radius-control)] border border-line p-3 sm:grid-cols-[minmax(0,1fr)_120px] sm:items-start">
              <div>
                <div className="font-bold">{l.description}</div>
                <div className="text-sm text-muted">{l.qty} sold at {kes(l.unit_price)} · {l.tax_treatment.replace('_', ' ')}</div>
                {l.product_id && l.sale_line_id ? (
                  <Choice
                    label="Returned goods"
                    value={l.return_disposition}
                    onChange={(v) => setRow(i, { return_disposition: v })}
                    options={[
                      { value: 'none', label: 'No goods returned' },
                      { value: 'restock', label: 'Returned and restocked' },
                      { value: 'damaged', label: 'Returned damaged' },
                    ]}
                  />
                ) : null}
              </div>
              <Field label="Qty to credit" error={errors[`q${i}`]}>
                {(p) => <Input {...p} inputMode="numeric" value={l.credit} onChange={(e) => setRow(i, { credit: e.target.value })} />}
              </Field>
            </div>
          ))}
          <details className="rounded-[var(--radius-control)] border border-line bg-paper p-3">
            <summary className="min-h-11 cursor-pointer content-center font-bold">Credit an amount instead (discount)</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <Field label="Description" hint="Example: Discount agreed on 12 Nov.">
                {(p) => <Input {...p} value={extra.description} maxLength={200} onChange={(e) => setExtra({ ...extra, description: e.target.value })} />}
              </Field>
              <Field label="Original invoice line" error={errors.discountLine}>
                {(p) => (
                  <select
                    {...p}
                    className="w-full min-h-11 rounded-[var(--radius-control)] border border-line bg-white px-3 py-2.5 text-navy focus:border-blue focus:outline-none focus-visible:outline-3 focus-visible:outline-blue/35"
                    value={extra.invoiceLineId}
                    onChange={(e) => setExtra({ ...extra, invoiceLineId: e.target.value })}
                  >
                    <option value="">Choose a line</option>
                    {doc.lines.map((l) => <option key={l.id} value={String(l.id)}>{l.description}</option>)}
                  </select>
                )}
              </Field>
              <Field label="Amount before VAT (KES)" hint="The selected invoice line's tax treatment and rate are preserved." error={errors.extra}>
                {(p) => <Input {...p} inputMode="numeric" value={extra.amount} onChange={(e) => setExtra({ ...extra, amount: e.target.value })} />}
              </Field>
            </div>
          </details>
          <Field label="Reason" hint="Printed on the credit note. Example: 2 reams returned damaged." error={errors.reason}>
            {(p) => <Input {...p} value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} />}
          </Field>
        </Card>
        <aside className="grid gap-3 lg:sticky lg:top-6">
          <Card className="grid gap-3">
            <Band label="Credit total" amount={totals.total} />
            <p className="m-0 text-sm text-muted">Invoice balance now {kes(doc.balance)}.</p>
            {excessCredit > 0 ? (
              <div className="grid gap-2">
                <Notice tone="info">{kes(excessCredit)} exceeds the invoice's remaining balance.</Notice>
                <Choice
                  label="Excess credit"
                  value={me.role === 'owner' ? overpay : 'credit'}
                  onChange={setOverpay}
                  options={[
                    ...(me.role === 'owner' ? [{ value: 'refund', label: 'Refund it' }] : []),
                    { value: 'credit', label: 'Keep as customer credit' },
                  ]}
                />
              </div>
            ) : null}
            <Button loading={busy} onClick={save}>Issue credit note</Button>
          </Card>
        </aside>
      </div>
    </>
  )
}
