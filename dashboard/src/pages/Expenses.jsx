import { useState } from 'react'
import { Band, Button, Card, Choice, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, Table, dateText, todayIso, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'
import { lastChoice, rememberChoice } from '../lib/prefs'

const METHOD = { cash: 'Cash', mpesa: 'M-Pesa', bank: 'Bank' }
const PRESETS = [
  { label: 'Rent', category: 'Rent', account: '6000' },
  { label: 'Salaries', category: 'Salaries', account: '6100' },
  { label: 'Transport', category: 'Transport', account: '6200' },
  { label: 'Other expenses', category: 'Other expenses', account: '6900' },
]
const EMPTY = { category: '', account: '', amount: '', method: lastChoice('payment.method', 'cash'), reference: '', occurred_at: todayIso(), note: '' }

export default function Expenses() {
  const [list, error, reload] = useLoad(() => get('/expenses/'))
  const [accounts, accError] = useLoad(() => get('/accounts/'))
  const [form, setForm] = useState(EMPTY)
  const [custom, setCustom] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)

  const expenseAccounts = (accounts || []).filter((a) => a.type === 'expense' && a.active)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const pickedPreset = !custom && PRESETS.some((p) => p.category === form.category && p.account === form.account)

  const pickPreset = (preset) => {
    setCustom(false)
    setForm({ ...form, category: preset.category, account: preset.account })
  }

  const setMethod = (method) => {
    setForm({ ...form, method })
    rememberChoice('payment.method', method)
  }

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
      setForm({ ...EMPTY, method: lastChoice('payment.method', 'cash') })
      setCustom(false)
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
        <h2 className="mb-4 text-[19px]">Record an expense</h2>
        <ErrorBox error={saveError} />
        {saved ? <div className="mb-4"><Notice>{saved}</Notice></div> : null}
        <form className="grid gap-5" onSubmit={submit}>
          <div className="grid gap-2">
            <span className="text-[12px] font-bold uppercase tracking-[0.08em]">What was it for?</span>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Expense type">
              {PRESETS.map((p) => {
                const on = !custom && form.category === p.category && form.account === p.account
                return (
                  <button
                    key={p.account}
                    type="button"
                    aria-pressed={on}
                    onClick={() => pickPreset(p)}
                    className={`min-h-11 rounded-[var(--radius-control)] border px-4 text-[15px] font-bold transition-colors duration-150 ${on ? 'border-navy bg-navy text-white' : 'border-navy/25 bg-white text-navy hover:border-navy hover:bg-paper'}`}
                  >
                    {p.label}
                  </button>
                )
              })}
              <button
                type="button"
                aria-pressed={custom}
                onClick={() => { setCustom(true); setForm({ ...form, category: '', account: '' }) }}
                className={`min-h-11 rounded-[var(--radius-control)] border px-4 text-[15px] font-bold transition-colors duration-150 ${custom ? 'border-navy bg-navy text-white' : 'border-dashed border-navy/40 bg-white text-navy hover:border-navy hover:bg-paper'}`}
              >
                Other…
              </button>
            </div>
          </div>

          {custom ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Category name" hint="Example: Airtime, Cleaning, Water.">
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
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Amount (KES)" hint="Whole shillings only.">
              {(p) => <Input {...p} value={form.amount} onChange={set('amount')} inputMode="numeric" required autoFocus={pickedPreset} />}
            </Field>
            <div className="grid gap-2">
              <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Paid from</span>
              <Choice label="Paid from" value={form.method} onChange={setMethod} options={[{ value: 'cash', label: 'Cash' }, { value: 'mpesa', label: 'M-Pesa' }, { value: 'bank', label: 'Bank' }]} />
            </div>
          </div>

          <details className="rounded-[var(--radius-control)] border border-line bg-paper p-3">
            <summary className="min-h-11 cursor-pointer content-center text-[15px] font-bold">More options: date, reference, note</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <Field label="Date" hint="Defaults to today.">
                {(p) => <Input {...p} type="date" value={form.occurred_at} onChange={set('occurred_at')} />}
              </Field>
              <Field label="Reference" optional hint="Receipt or payment code.">
                {(p) => <Input {...p} value={form.reference} onChange={set('reference')} maxLength={60} />}
              </Field>
              <Field label="Note" optional className="sm:col-span-2">
                {(p) => <Input {...p} value={form.note} onChange={set('note')} maxLength={300} />}
              </Field>
            </div>
          </details>

          <div><Button loading={busy} type="submit" disabled={!form.category || !form.account || !form.amount}>Save expense</Button></div>
        </form>
      </Card>

      {!list && !error ? <Loading /> : null}
      {list && !list.length ? <Empty title="No expenses recorded yet">Press an expense type above and add the amount.</Empty> : null}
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
