import { useState } from 'react'
import { Button, Dialog, ErrorBox, Field, Input, Notice, Select, Table, dateText } from './ui'
import { post } from '../lib/api'
import { kes } from '../lib/money'

function deadlineText(value) {
  if (!value) return ''
  return new Date(value).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function isOverdue(value) {
  return Boolean(value) && new Date(value).getTime() < Date.now()
}

// Shared list for the dashboard and Returns page. Only owners see the action.
export function RefundDueTable({ rows, canRefund = false, onChanged }) {
  const [target, setTarget] = useState(null)
  const [method, setMethod] = useState('cash')
  const [reference, setReference] = useState('')
  const [amount, setAmount] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState('')

  const open = (row) => {
    setTarget(row)
    setMethod('cash')
    setReference('')
    setAmount(String(row.amount || ''))
    setError(null)
  }

  const close = () => {
    if (!busy) setTarget(null)
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setNotice('')
    try {
      await post(`/cancellations/${target.id}/refund/`, {
        method,
        reference: reference.trim(),
        amount: Number(amount),
      })
      setNotice(`Refund for ${target.order_number} recorded as paid.`)
      setTarget(null)
      onChanged?.()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-2">
      {notice ? <Notice>{notice}</Notice> : null}
      <Table head={['Order', 'Cancelled', { label: 'Amount', right: true }, 'Refund by', ...(canRefund ? [{ label: '', right: true }] : [])]}>
        {rows.map((r) => {
          const overdue = isOverdue(r.due_by)
          return (
            <tr key={r.id}>
              <td className="font-bold">{r.order_number}</td>
              <td>{dateText(r.cancelled_at)}</td>
              <td className="text-right font-bold tnum">{kes(r.amount)}</td>
              <td>
                <span className={overdue ? 'font-bold text-danger' : ''}>{deadlineText(r.due_by)}</span>
                {overdue ? <span className="block text-sm text-danger">Overdue</span> : null}
              </td>
              {canRefund ? (
                <td className="text-right">
                  <Button variant="secondary" onClick={() => open(r)}>Record refund</Button>
                </td>
              ) : null}
            </tr>
          )
        })}
      </Table>

      <Dialog open={!!target} title={`Record refund: ${target?.order_number || ''}`} onClose={close}>
        <form className="grid gap-4" onSubmit={submit}>
          <p className="m-0 text-sm text-muted">
            When a paid order is cancelled, the deposit must be refunded within 24 hours. This records the payment and clears the refund queue.
          </p>
          <ErrorBox error={error} />
          <Field label="Amount (KES)" hint="Default is the full deposit paid. You can enter a smaller agreed amount.">
            {(p) => (
              <Input
                {...p}
                inputMode="numeric"
                value={amount}
                onChange={(e) => setAmount(e.target.value.replace(/[^0-9]/g, ''))}
                required
              />
            )}
          </Field>
          <Field label="Refund method">
            {(p) => (
              <Select {...p} value={method} onChange={(e) => setMethod(e.target.value)}>
                <option value="cash">Cash</option>
                <option value="mpesa">M-Pesa</option>
                <option value="bank">Bank</option>
              </Select>
            )}
          </Field>
          <Field label="Reference" hint="Required. Example: cash receipt note or M-Pesa code.">
            {(p) => (
              <Input
                {...p}
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                minLength={2}
                maxLength={60}
                required
              />
            )}
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={close} disabled={busy}>Cancel</Button>
            <Button type="submit" loading={busy} disabled={!amount || !reference.trim()}>Record refund</Button>
          </div>
        </form>
      </Dialog>
    </div>
  )
}
