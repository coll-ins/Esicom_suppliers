import { useState } from 'react'
import { Band, Button, Card, ErrorBox, Empty, Field, Input, Loading, Notice, PageHeader, Select, Table, dateText, todayIso, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'

const METHOD = { cash: 'Cash', mpesa: 'M-Pesa', bank: 'Bank' }
const EMPTY = { category: '', account: '', amount: '', method: 'cash', reference: '', occurred_at: todayIso(), note: '' }

export default function Expenses() {
  const [list, error, reload] = useLoad(() => get('/expenses/'))
  const [accounts, accError] = useLoad(() => get('/accounts/'))
  const [form, setForm] = useState(EMPTY)
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)

  const expenseAccounts = (accounts || []).filter((a) => a.type === 'expense' && a.active)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setSaveError(null)
    setSaved(null)
    try {
      const created = await post('/expenses/', {
        category: form.category,
        account: form.account,
        amount: Number(form.amount),
        method: form.method,
        reference: form.reference,
        occurred_at: form.occurred_at,
        note: form.note,
      })
      setSaved(`Recorded ${kes(created.amount)} for ${created.category}.`)
      setForm({ ...EMPTY, account: form.account })
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const total = (list || []).reduce((s, row) => s + row.amount, 0)

  return (
    <>
      <PageHeader title="Expenses">Record rent, salaries, transport and other business costs. Owner and admin only.</PageHeader>
      <ErrorBox error={error || accError} onRetry={error ? reload : undefined} />

      <Card className="mb-6">
        <h2 className="mb-4 text-[18px]">Record an expense</h2>
        <ErrorBox error={saveError} />
        {saved ? <div className="mb-4"><Notice>{saved}</Notice></div> : null}
        <form className="grid gap-4" onSubmit={submit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Category" hint="Example: Rent, Transport, Salaries.">
              {(p) => <Input {...p} value={form.category} onChange={set('category')} maxLength={80} required />}
            </Field>
            <Field label="Expense account">
              {(p) => (
                <Select {...p} value={form.account} onChange={set('account')} required>
                  <option value="">Choose an account</option>
                  {expenseAccounts.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}
                </Select>
              )}
            </Field>
            <Field label="Amount (KES)" hint="Whole shillings only.">
              {(p) => <Input {...p} value={form.amount} onChange={set('amount')} inputMode="numeric" required />}
            </Field>
            <Field label="Paid from">
              {(p) => (
                <Select {...p} value={form.method} onChange={set('method')}>
                  <option value="cash">Cash</option>
                  <option value="mpesa">M-Pesa</option>
                  <option value="bank">Bank</option>
                </Select>
              )}
            </Field>
            <Field label="Date" hint="Defaults to today.">
              {(p) => <Input {...p} type="date" value={form.occurred_at} onChange={set('occurred_at')} />}
            </Field>
            <Field label="Reference" optional hint="Receipt or payment code.">
              {(p) => <Input {...p} value={form.reference} onChange={set('reference')} maxLength={60} />}
            </Field>
          </div>
          <Field label="Note" optional>
            {(p) => <Input {...p} value={form.note} onChange={set('note')} maxLength={300} />}
          </Field>
          <div><Button loading={busy} type="submit" disabled={!form.category || !form.account || !form.amount}>Save expense</Button></div>
        </form>
      </Card>

      {!list && !error ? <Loading /> : null}
      {list && !list.length ? <Empty title="No expenses recorded yet">Use the form above to record the first one.</Empty> : null}
      {list?.length ? (
        <>
          <Band label="Expenses listed" amount={total} sub={`${list.length} ${list.length === 1 ? 'entry' : 'entries'}`} className="mb-4" />
          <Table head={['Date', 'Category', 'Account', 'Paid from', 'Reference', { label: 'Amount', right: true }]}>
            {list.map((row) => (
              <tr key={row.id}>
                <td>{dateText(row.occurred_at)}</td>
                <td className="font-bold">{row.category}{row.note ? <span className="block text-sm font-normal text-muted">{row.note}</span> : null}</td>
                <td>{row.account}</td>
                <td>{METHOD[row.method] || row.method}</td>
                <td>{row.reference || 'None'}</td>
                <td className="text-right font-bold tnum">{kes(row.amount)}</td>
              </tr>
            ))}
          </Table>
        </>
      ) : null}
    </>
  )
}
