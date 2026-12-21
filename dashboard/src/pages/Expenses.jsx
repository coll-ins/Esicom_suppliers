import { useState } from 'react'
import { Band, Button, Card, Choice, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, Table, dateText, todayIso, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'
import { lastChoice, rememberChoice } from '../lib/prefs'

const METHOD = { cash: 'Cash', mpesa: 'M-Pesa', bank: 'Bank' }

const EXPENSE_CATEGORIES = [
  { label: 'Rent', category: 'Rent', account: '6000' },
  { label: 'Salaries', category: 'Salaries', account: '6100' },
  { label: 'Transport', category: 'Transport', account: '6200' },
  { label: 'Utilities', category: 'Utilities', account: '6900' },
  { label: 'Airtime & internet', category: 'Airtime & internet', account: '6900' },
  { label: 'Cleaning', category: 'Cleaning', account: '6900' },
  { label: 'Printing & stationery', category: 'Printing & stationery', account: '6900' },
  { label: 'Maintenance & repairs', category: 'Maintenance & repairs', account: '6900' },
  { label: 'Marketing & ads', category: 'Marketing & advertising', account: '6900' },
  { label: 'Fuel', category: 'Fuel', account: '6900' },
  { label: 'Office supplies', category: 'Office supplies', account: '6900' },
  { label: 'Meals & refreshments', category: 'Meals & refreshments', account: '6900' },
  { label: 'Insurance', category: 'Insurance', account: '6900' },
  { label: 'Bank charges', category: 'Bank charges', account: '6900' },
  { label: 'Miscellaneous', category: 'Miscellaneous', account: '6900' },
  { label: 'Other (custom)', category: '', account: '', custom: true },
]

const EMPTY = { category: '', account: '', amount: '', method: lastChoice('payment.method', 'cash'), reference: '', occurred_at: todayIso(), note: '' }

export default function Expenses() {
  const [list, error, reload] = useLoad(() => get('/expenses/'))
  const [accounts, accError] = useLoad(() => get('/accounts/'))
  const [form, setForm] = useState(EMPTY)
  const [custom, setCustom] = useState(false)
  const [step, setStep] = useState(1)
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)

  const expenseAccounts = (accounts || []).filter((a) => a.type === 'expense' && a.active)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const pickCategory = (cat) => {
    if (cat.custom) {
      setCustom(true)
      setForm({ ...form, category: '', account: '' })
    } else {
      setCustom(false)
      setForm({ ...form, category: cat.category, account: cat.account })
      setStep(2)
    }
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
      setStep(1)
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const total = (list || []).reduce((s, row) => s + row.amount, 0)

  const steps = ['Category', 'Amount', 'Payment']

  const progress = (
    <div className="mb-6 grid gap-2" aria-label={`Progress: step ${step} of ${steps.length}`}>
      <div className="flex items-center gap-1 sm:gap-2">
        {steps.map((s, i) => (
          <div key={s} className="flex items-center gap-1 sm:gap-2">
            <span className={`grid size-8 shrink-0 place-items-center rounded-full text-[13px] font-bold ${i + 1 === step ? 'hop bg-navy text-white ring-2 ring-blue/30 ring-offset-2' : i + 1 < step ? 'bg-blue text-white' : 'bg-paper text-muted border border-line'}`}>{i + 1}</span>
            <span className={`hidden text-[13px] font-bold lg:inline ${i + 1 === step ? 'text-navy' : 'text-muted'}`}>{s}</span>
            {i < steps.length - 1 ? <span className={`mx-0.5 h-px w-4 shrink-0 sm:w-8 lg:w-10 ${i + 1 < step ? 'bg-blue' : 'bg-line'}`} /> : null}
          </div>
        ))}
      </div>
    </div>
  )

  return (
    <>
      <PageHeader title="Expenses">Record rent, salaries, transport and other business costs. Owner and admin only.</PageHeader>
      <ErrorBox error={error || accError} onRetry={error ? reload : undefined} />
      {saved ? <div className="mb-4"><Notice>{saved}</Notice></div> : null}

      {progress}
      <ErrorBox error={saveError} />

      {step === 1 && (
        <div className="grid gap-4">
          <h2 className="text-[18px]">What was it for?</h2>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
            {EXPENSE_CATEGORIES.map((cat) => (
              <button
                key={cat.label}
                type="button"
                onClick={() => pickCategory(cat)}
                className="min-h-11 rounded-[var(--radius-control)] border border-navy/25 bg-white px-3 py-2 text-left text-[14px] font-bold text-navy transition-colors duration-150 hover:border-navy hover:bg-paper"
              >
                {cat.label}
              </button>
            ))}
          </div>
          {custom ? (
            <Card className="grid gap-4">
              <Field label="Category name" hint="Example: Airtime, Cleaning, Water.">
                {(p) => <Input {...p} value={form.category} onChange={set('category')} maxLength={80} required autoFocus />}
              </Field>
              <Field label="Expense account">
                {(p) => (
                  <Select {...p} value={form.account} onChange={set('account')} required>
                    <option value="">Choose an account</option>
                    {expenseAccounts.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}
                  </Select>
                )}
              </Field>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" type="button" onClick={() => { setCustom(false); setForm({ ...form, category: '', account: '' }) }}>Back</Button>
                <Button type="button" onClick={() => setStep(2)} disabled={!form.category || !form.account}>Next</Button>
              </div>
            </Card>
          ) : null}
        </div>
      )}

      {step === 2 && (
        <div className="grid gap-4 max-w-md">
          <div className="text-sm text-muted">Category: <b>{form.category}</b></div>
          <Field label="Amount (KES)" hint="Whole shillings only.">
            {(p) => <Input {...p} value={form.amount} onChange={set('amount')} inputMode="numeric" required autoFocus />}
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setStep(1)}>Back</Button>
            <Button type="button" onClick={() => setStep(3)} disabled={!form.amount || Number(form.amount) <= 0}>Next</Button>
          </div>
        </div>
      )}

      {step === 3 && (
        <form className="grid gap-4" onSubmit={submit}>
          <div className="text-sm text-muted">Category: <b>{form.category}</b> · Amount: <b>{kes(Number(form.amount || 0))}</b></div>
          <div className="grid gap-2">
            <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Paid from</span>
            <Choice label="Paid from" value={form.method} onChange={setMethod} options={[{ value: 'cash', label: 'Cash' }, { value: 'mpesa', label: 'M-Pesa' }, { value: 'bank', label: 'Bank' }]} />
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
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setStep(2)}>Back</Button>
            <Button loading={busy} type="submit" disabled={!form.category || !form.account || !form.amount || Number(form.amount) <= 0}>Save expense</Button>
          </div>
        </form>
      )}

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
