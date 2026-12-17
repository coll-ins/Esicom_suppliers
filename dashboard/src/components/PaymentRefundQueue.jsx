import { useState } from 'react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { kes } from '../lib/money'
import { Button, Dialog, Empty, ErrorBox, Field, Input, Loading, Notice, useLoad } from './ui'

export default function PaymentRefundQueue() {
  const { me } = useAuth()
  const canApprove = me?.permissions?.includes('refund.approve')
  const [rows, error, reload] = useLoad(() => get('/payments/refunds-due/'), [])
  const [users, usersError] = useLoad(() => canApprove ? get('/users/') : Promise.resolve([]), [canApprove])
  const [assignees, setAssignees] = useState({})
  const [target, setTarget] = useState(null)
  const [form, setForm] = useState({ amount: '', method: 'mpesa', reference: '', note: '' })
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState(null)
  const [notice, setNotice] = useState('')
  const staff = (users || []).filter((u) => u.active && u.role === 'staff')

  const act = async (fn) => {
    setBusy(true)
    setActionError(null)
    setNotice('')
    try {
      await fn()
      await reload()
    } catch (e) {
      setActionError(e)
    } finally {
      setBusy(false)
    }
  }

  const assign = (row) => act(async () => {
    const raw = assignees[row.id] ?? row.assigned_to?.id ?? ''
    await post(`/payments/${row.id}/refund-assignee/`, { staff_id: raw ? Number(raw) : null })
    setNotice(`Refund follow-up assignment updated for ${row.customer.name}.`)
  })

  const record = (e) => {
    e.preventDefault()
    if (!target) return
    act(async () => {
      await post(`/payments/${target.id}/refund/`, {
        amount: form.amount || undefined,
        method: form.method,
        reference: form.reference.trim(),
        note: form.note.trim(),
      })
      setTarget(null)
      setNotice(`Refund recorded for ${target.customer.name}.`)
    })
  }

  return (
    <section className="mb-6 grid gap-3" aria-labelledby="payment-refunds-title">
      <div>
        <h2 id="payment-refunds-title" className="m-0 text-lg font-bold">Payment overpayments to refund</h2>
        <p className="mb-0 mt-1 text-sm text-muted">The excess stays in Customer Deposits (2100), is not applied to another invoice, and must be paid out by the owner.</p>
      </div>
      <ErrorBox error={error || usersError || actionError} onRetry={reload} />
      {notice ? <Notice>{notice}</Notice> : null}
      {!rows && !error ? <Loading /> : null}
      {rows?.length === 0 ? <Empty title="No payment refunds due">New overpayments appear here until the owner records them as paid.</Empty> : null}
      {rows?.length ? (
        <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-card)] border border-line bg-white">
          {rows.map((row) => (
            <li key={row.id} className="grid gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_minmax(220px,auto)] sm:items-center">
              <div className="min-w-0">
                <p className="m-0 font-bold">{row.customer.name} · {kes(row.refund_due)} due</p>
                <p className="m-0 mt-1 text-sm text-muted">
                  Payment {row.method_label}, {row.received_on}{row.reference ? `, ${row.reference}` : ''}
                  {row.invoices.length ? ` · ${row.invoices.map((i) => i.number).join(', ')}` : ''}
                  {row.customer.phone ? ` · ${row.customer.phone}` : ''}
                </p>
                <p className="m-0 mt-1 text-sm text-muted">The owner contacts the customer. Staff follow-up is internal.</p>
              </div>
              <div className="grid gap-2 sm:min-w-56">
                {canApprove ? (
                  <>
                    <Field label="Assigned staff">
                      {(p) => (
                        <select
                          {...p}
                          className="min-h-11 w-full rounded-[var(--radius-control)] border border-line bg-white px-3 py-2.5 text-navy"
                          value={assignees[row.id] ?? row.assigned_to?.id ?? ''}
                          onChange={(e) => setAssignees({ ...assignees, [row.id]: e.target.value })}
                        >
                          <option value="">Not assigned</option>
                          {staff.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
                        </select>
                      )}
                    </Field>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" loading={busy} onClick={() => assign(row)}>Save assignment</Button>
                      <Button loading={busy} onClick={() => { setTarget(row); setForm({ amount: String(row.refund_due), method: 'mpesa', reference: '', note: '' }); setActionError(null) }}>Record refund paid</Button>
                    </div>
                  </>
                ) : (
                  <p className="m-0 text-sm font-bold">Assigned to: {row.assigned_to?.name || 'Owner to assign'}</p>
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      <Dialog open={!!target} title="Record payment refund" onClose={() => setTarget(null)}>
        {target ? <p className="m-0">Refund to {target.customer.name}. Remaining due: {kes(target.refund_due)}.</p> : null}
        <ErrorBox error={actionError} />
        <form className="grid gap-4" onSubmit={record}>
          <Field label="Amount paid (KES)" hint="You may record a partial refund; the balance stays due.">
            {(p) => <Input {...p} type="number" min="1" max={target?.refund_due} step="1" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />}
          </Field>
          <Field label="Refund method">
            {(p) => <select {...p} className="min-h-11 w-full rounded-[var(--radius-control)] border border-line bg-white px-3 py-2.5 text-navy" value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>
              <option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="bank">Bank</option>
            </select>}
          </Field>
          <Field label={form.method === 'cash' ? 'Reference' : 'M-Pesa or bank reference'} optional={form.method === 'cash'}>
            {(p) => <Input {...p} required={form.method !== 'cash'} maxLength={60} value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} />}
          </Field>
          <Field label="Note" optional>
            {(p) => <Input {...p} maxLength={200} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />}
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setTarget(null)}>Cancel</Button>
            <Button type="submit" loading={busy}>Record paid refund</Button>
          </div>
        </form>
      </Dialog>
    </section>
  )
}
