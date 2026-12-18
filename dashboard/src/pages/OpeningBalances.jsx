import { useState } from 'react'
import { Button, Card, Dialog, ErrorBox, Field, Input, Loading, Notice, Select, useLoad } from '../components/ui'
import { get, post, put } from '../lib/api'

const money = (value) => Number(value || 0).toLocaleString('en-KE')

function newStockRow() {
  return { product_id: '', quantity: '', unit_cost: '' }
}
function newReceivableRow() {
  return { customer_id: '', amount: '' }
}
function newAccountRow() {
  return { account_code: '', description: '', amount: '' }
}

function BlankRows({ children }) {
  return <p className="m-0 text-sm text-muted">{children}</p>
}

function OpeningBalanceForm({ data, reload }) {
  const { record, options, preview: savedPreview } = data
  const [draft, setDraft] = useState(null)
  const [preview, setPreview] = useState(null)
  const [approveName, setApproveName] = useState('')
  const [busy, setBusy] = useState(null)
  const [actionError, setActionError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [confirmPost, setConfirmPost] = useState(false)
  const posted = record.status === 'posted'
  const v = draft || { cut_off_date: record.cut_off_date || '2027-01-01', figures: record.figures }
  const figures = v.figures
  const shown = preview || savedPreview
  const dirty = Boolean(draft)

  const setFigures = (next) => {
    setDraft({ ...v, figures: next })
    setPreview(null)
    setNotice(null)
    setActionError(null)
  }
  const setFigure = (key, value) => setFigures({ ...figures, [key]: value })
  const setRows = (key, rows) => setFigures({ ...figures, [key]: rows })
  const changeRow = (key, index, field, value) => {
    const rows = figures[key].map((row, i) => (i === index ? { ...row, [field]: value } : row))
    setRows(key, rows)
  }
  const removeRow = (key, index) => setRows(key, figures[key].filter((_, i) => i !== index))
  const addRow = (key, make) => setRows(key, [...(figures[key] || []), make()])

  const run = async (kind, fn) => {
    setBusy(kind)
    setActionError(null)
    setNotice(null)
    try {
      await fn()
    } catch (err) {
      setActionError(err)
    } finally {
      setBusy(null)
    }
  }

  const doPreview = () => run('preview', async () => {
    const res = await post('/opening-balance/preview/', v)
    setPreview(res.preview)
  })

  const saveDraft = () => run('save', async () => {
    const res = await put('/opening-balance/', v)
    setDraft(null)
    setPreview(null)
    reload()
    setNotice(res.record.status === 'draft' ? 'Draft saved.' : 'Draft saved.')
  })

  const approve = () => run('approve', async () => {
    await post('/opening-balance/approve/', { approved_name: approveName, digest: savedPreview.digest })
    setApproveName('')
    reload()
    setNotice('Opening balances approved. Review and post the opening journal when ready.')
  })

  const postBalances = () => run('post', async () => {
    await post('/opening-balance/post/', { digest: savedPreview.digest })
    setConfirmPost(false)
    reload()
    setNotice('Opening balances posted.')
  })

  return (
    <Card className="grid gap-5">
      <div>
        <h2 className="text-[20px]">Opening balances</h2>
        <p className="m-0 mt-1 text-muted">
          Enter the figures at the cut-off date, check the preview, approve the exact figures, then post once.
          Books start at the cut-off date. Do not enter pre-go-live sales or payments here.
        </p>
      </div>

      <ErrorBox error={actionError} />
      {notice ? <Notice>{notice}</Notice> : null}
      {posted ? (
        <Notice>
          Posted on {record.posted_at ? new Date(record.posted_at).toLocaleString() : 'the cut-off date'}.
          Journal {record.journal_number}. Opening balances are now locked.
        </Notice>
      ) : null}
      {record.status === 'approved' ? (
        <Notice tone="info">
          Approved by {record.approved_name}
          {record.approved_at ? ` on ${new Date(record.approved_at).toLocaleString()}` : ''}. Still waiting to post.
        </Notice>
      ) : null}
      {record.status === 'draft' && record.id && !dirty ? (
        <Notice tone="info">Draft saved. Check the preview, then approve the exact figures.</Notice>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Cut-off date" hint="Books start at 00:00 Africa/Nairobi on this date. Agreed go-live date: 2027-01-01.">
          {(p) => (
            <Input
              {...p}
              type="date"
              value={v.cut_off_date}
              disabled={posted}
              onChange={(e) => { setDraft({ ...v, cut_off_date: e.target.value }); setPreview(null); setNotice(null) }}
            />
          )}
        </Field>
      </div>

      <section className="grid gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="m-0 text-[17px]">Stock on the shelf</h3>
          {!posted ? <Button type="button" variant="secondary" onClick={() => addRow('stock', newStockRow)}>Add stock item</Button> : null}
        </div>
        <p className="m-0 text-sm text-muted">
          Add products in Stock first with starting stock 0. Use the physical count quantity and FIFO unit cost here.
        </p>
        {options.products.length === 0 ? <BlankRows>No active products yet.</BlankRows> : null}
        {(figures.stock || []).length === 0 ? <BlankRows>No stock items added.</BlankRows> : null}
        {(figures.stock || []).map((row, i) => (
          <div key={i} className="grid gap-2 rounded-[var(--radius-control)] border border-line p-3 sm:grid-cols-[minmax(0,1fr)_110px_130px_auto] sm:items-end">
            <Field label="Product">
              {(p) => (
                <Select {...p} value={row.product_id} disabled={posted} onChange={(e) => changeRow('stock', i, 'product_id', e.target.value)}>
                  <option value="">Choose product</option>
                  {options.products.map((prod) => (
                    <option key={prod.id} value={prod.id}>{prod.name} ({prod.on_hand} on hand)</option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Quantity">
              {(p) => <Input {...p} inputMode="numeric" value={row.quantity} disabled={posted} onChange={(e) => changeRow('stock', i, 'quantity', e.target.value)} />}
            </Field>
            <Field label="Unit cost (KES)">
              {(p) => <Input {...p} inputMode="numeric" value={row.unit_cost} disabled={posted} onChange={(e) => changeRow('stock', i, 'unit_cost', e.target.value)} />}
            </Field>
            {!posted ? <Button type="button" variant="secondary" onClick={() => removeRow('stock', i)}>Remove</Button> : null}
          </div>
        ))}
      </section>

      <section className="grid gap-3">
        <h3 className="m-0 text-[17px]">Cash, M-Pesa and bank</h3>
        <div className="grid gap-4 sm:grid-cols-3">
          {[
            ['cash', 'Cash in hand (KES)'],
            ['mpesa', 'M-Pesa balance (KES)'],
            ['bank', 'Bank balance (KES)'],
          ].map(([key, label]) => (
            <Field key={key} label={label}>
              {(p) => (
                <Input
                  {...p}
                  inputMode="numeric"
                  value={figures[key]}
                  disabled={posted}
                  onChange={(e) => setFigure(key, e.target.value)}
                />
              )}
            </Field>
          ))}
        </div>
      </section>

      <section className="grid gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="m-0 text-[17px]">Unpaid customer invoices (receivables)</h3>
          {!posted ? <Button type="button" variant="secondary" onClick={() => addRow('receivables', newReceivableRow)}>Add customer balance</Button> : null}
        </div>
        {options.customers.length === 0 ? <BlankRows>No active customers yet. Add customers first if customers owe money.</BlankRows> : null}
        {(figures.receivables || []).map((row, i) => (
          <div key={i} className="grid gap-2 rounded-[var(--radius-control)] border border-line p-3 sm:grid-cols-[minmax(0,1fr)_140px_auto] sm:items-end">
            <Field label="Customer">
              {(p) => (
                <Select {...p} value={row.customer_id} disabled={posted} onChange={(e) => changeRow('receivables', i, 'customer_id', e.target.value)}>
                  <option value="">Choose customer</option>
                  {options.customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              )}
            </Field>
            <Field label="Amount owed (KES)">
              {(p) => <Input {...p} inputMode="numeric" value={row.amount} disabled={posted} onChange={(e) => changeRow('receivables', i, 'amount', e.target.value)} />}
            </Field>
            {!posted ? <Button type="button" variant="secondary" onClick={() => removeRow('receivables', i)}>Remove</Button> : null}
          </div>
        ))}
      </section>

      {[
        ['other_assets', 'Other assets', options.asset_accounts],
        ['liabilities', 'Liabilities owed', options.liability_accounts],
      ].map(([key, title, accounts]) => (
        <section key={key} className="grid gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="m-0 text-[17px]">{title}</h3>
            {!posted ? <Button type="button" variant="secondary" onClick={() => addRow(key, newAccountRow)}>Add line</Button> : null}
          </div>
          {(figures[key] || []).map((row, i) => (
            <div key={i} className="grid gap-2 rounded-[var(--radius-control)] border border-line p-3 sm:grid-cols-[230px_minmax(0,1fr)_140px_auto] sm:items-end">
              <Field label="Account">
                {(p) => (
                  <Select {...p} value={row.account_code} disabled={posted} onChange={(e) => changeRow(key, i, 'account_code', e.target.value)}>
                    <option value="">Choose account</option>
                    {accounts.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}
                  </Select>
                )}
              </Field>
              <Field label="Description">
                {(p) => <Input {...p} value={row.description} disabled={posted} onChange={(e) => changeRow(key, i, 'description', e.target.value)} />}
              </Field>
              <Field label="Amount (KES)">
                {(p) => <Input {...p} inputMode="numeric" value={row.amount} disabled={posted} onChange={(e) => changeRow(key, i, 'amount', e.target.value)} />}
              </Field>
              {!posted ? <Button type="button" variant="secondary" onClick={() => removeRow(key, i)}>Remove</Button> : null}
            </div>
          ))}
        </section>
      ))}

      {!posted ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" loading={busy === 'preview'} disabled={Boolean(busy)} onClick={doPreview}>Preview opening journal</Button>
          <Button type="button" loading={busy === 'save'} disabled={Boolean(busy)} onClick={saveDraft}>Save draft</Button>
        </div>
      ) : null}
      {dirty ? <p className="m-0 text-sm text-muted">Save changes before approving or posting.</p> : null}

      {shown ? (
        <section className="grid gap-3 border-t border-line pt-4">
          <h3 className="m-0 text-[17px]">Preview</h3>
          <div className="grid gap-2 text-[15px] sm:grid-cols-2">
            <div>Stock value: <strong>KES {money(shown.stock_value)}</strong></div>
            <div>Cash + M-Pesa + bank: <strong>KES {money(shown.cash_total)}</strong></div>
            <div>Receivables: <strong>KES {money(shown.receivables_total)}</strong></div>
            <div>Total assets (debits): <strong>KES {money(shown.assets_total)}</strong></div>
            <div>Liabilities: <strong>KES {money(shown.liabilities_total)}</strong></div>
            <div>Opening balance equity: <strong>KES {money(shown.equity_amount)}</strong></div>
          </div>
          <div className="overflow-x-auto rounded-[var(--radius-card)] border border-line">
            <table className="w-full border-collapse text-left text-[14px] sm:text-[15px]">
              <thead>
                <tr className="border-b-2 border-navy bg-white text-navy">
                  <th className="px-2 py-2.5 text-[11px] font-bold uppercase tracking-[0.08em] sm:px-3">Account</th>
                  <th className="px-2 py-2.5 text-right text-[11px] font-bold uppercase tracking-[0.08em] sm:px-3">Debit (KES)</th>
                  <th className="px-2 py-2.5 text-right text-[11px] font-bold uppercase tracking-[0.08em] sm:px-3">Credit (KES)</th>
                </tr>
              </thead>
              <tbody className="[&_td]:border-b [&_td]:border-line [&_td]:px-2 [&_td]:py-2.5 sm:[&_td]:px-3 [&_tr:last-child_td]:border-b-0">
                {shown.lines.map((line) => (
                  <tr key={line.account_code}>
                    <td>{line.account_code} {line.account_name}</td>
                    <td className="text-right">{line.debit ? money(line.debit) : ''}</td>
                    <td className="text-right">{line.credit ? money(line.credit) : ''}</td>
                  </tr>
                ))}
                <tr className="font-bold">
                  <td>Total</td>
                  <td className="text-right">{money(shown.debit_total)}</td>
                  <td className="text-right">{money(shown.credit_total)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          {shown.lines.length === 0 ? <p className="m-0 text-sm text-muted">No figures entered yet.</p> : null}
          {shown.balanced ? null : <Notice tone="warn">The preview does not balance. Check the amounts.</Notice>}
        </section>
      ) : null}

      {!posted && record.status === 'draft' ? (
        <section className="grid gap-3 border-t border-line pt-4">
          <h3 className="m-0 text-[17px]">Owner approval</h3>
          <p className="m-0 text-sm text-muted">Type your name to approve the saved draft and cut-off date. You can still save a change after approval, but you must approve again before posting.</p>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
            <Field label="Approved by (your name)">
              {(p) => <Input {...p} value={approveName} maxLength={150} onChange={(e) => setApproveName(e.target.value)} />}
            </Field>
            <Button type="button" loading={busy === 'approve'} disabled={Boolean(busy) || dirty || !record.id} onClick={approve}>Approve exact figures</Button>
          </div>
        </section>
      ) : null}

      {!posted && record.status === 'approved' ? (
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <Button type="button" disabled={Boolean(busy) || dirty} onClick={() => setConfirmPost(true)}>Post opening balances</Button>
          <span className="text-sm text-muted">This posts one opening journal and sets starting stock. It cannot be undone.</span>
        </div>
      ) : null}

      <Dialog open={confirmPost} title="Post opening balances?" onClose={() => setConfirmPost(false)}>
        <p className="m-0">This posts the approved opening journal dated {record.cut_off_date} and sets starting stock. After posting, the opening balances are locked.</p>
        <div className="flex flex-wrap justify-end gap-2">
          <Button type="button" variant="secondary" onClick={() => setConfirmPost(false)}>Cancel</Button>
          <Button type="button" loading={busy === 'post'} onClick={postBalances}>Post opening balances</Button>
        </div>
      </Dialog>
    </Card>
  )
}

export default function OpeningBalances() {
  const [data, error, reload] = useLoad(() => get('/opening-balance/'))
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return <Card><Loading /></Card>
  return <OpeningBalanceForm key={data.record.id || 'new'} data={data} reload={reload} />
}
