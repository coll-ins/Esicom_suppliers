import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Share from '../components/Share'
import {
  Band, Button, ButtonLink, Card, Check, Choice, ErrorBox, Field, Input, Notice, PageHeader, TotalsRows, todayIso, useLoad,
} from '../components/ui'
import { get, newKey, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { kes, saleTotals } from '../lib/money'
import { lastChoice, rememberChoice } from '../lib/prefs'
import { stockError, textError, wholeKes, wholeQty } from '../lib/validate'

let nextKey = 1


export default function Sell({ mode }) {
  const quotation = mode === 'quotation'
  const { me } = useAuth()
  const percent = me.vat_percent
  const [withVat, setWithVat] = useState(false)
  const [params] = useSearchParams()
  const leadId = params.get('lead')
  const [products] = useLoad(() => get('/products/'))
  const [customers] = useLoad(() => get('/customers/'))
  const [customer, setCustomer] = useState(() => (quotation ? null : { kind: 'walkin' }))
  const [showProfiles, setShowProfiles] = useState(false)
  const [profileQuery, setProfileQuery] = useState('')
  const [newCust, setNewCust] = useState(false)
  const [newCustFields, setNewCustFields] = useState({ name: '', phone: '', email: '', billing: 'per_sale' })
  const [lines, setLines] = useState([])

  const [payMode, setPayMode] = useState('now')
  const [pay, setPay] = useState(() => ({ method: lastChoice('payment.method', 'mpesa'), amount: '', reference: '', overpay: 'refund', receipt: false }))
  const [dueOn, setDueOn] = useState('')
  const [validUntil, setValidUntil] = useState('')
  const [wizard, setWizard] = useState(0)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [lead, setLead] = useState(null)
  const [saveKey, setSaveKey] = useState(newKey)

  useEffect(() => {
    if (!quotation || !leadId) return
    get('/leads/').then((rows) => {
      const l = rows.find((r) => String(r.id) === leadId)
      if (!l) return
      setLead(l)
      setCustomer({ kind: 'new', fields: { name: l.company || l.name, phone: l.phone, email: l.email, billing: 'per_sale' } })
    }).catch(() => {})
  }, [quotation, leadId])

  const parsed = lines.map((l) => ({ ...l, q: wholeQty(l.qty), p: wholeKes(l.unitPrice, 'Unit price') }))
  const valid = parsed.filter((l) => l.q.value && l.p.value !== undefined)
  const totals = saleTotals(valid.map((l) => ({ qty: l.q.value, unitPrice: l.p.value, vatExempt: l.vatExempt || !withVat })), percent)

  const stockProblems = useMemo(() => {
    if (quotation) return {}
    const wanted = {}
    for (const l of parsed) if (l.productId && l.q.value) wanted[l.productId] = (wanted[l.productId] || 0) + l.q.value
    const out = {}
    for (const l of parsed) {
      if (!l.productId) continue
      const msg = stockError(l.description, wanted[l.productId] || 0, l.onHand)
      if (msg) out[l.key] = msg
    }
    return out
  }, [parsed, quotation])

  const isWalkIn = customer?.kind === 'walkin'
  const effectivePay = isWalkIn ? 'now' : payMode
  const amount = wholeKes(pay.amount === '' ? String(totals.total) : pay.amount, 'Amount paid', { min: 1 })
  const overpaid = amount.value !== undefined ? amount.value - totals.total : 0
  const onTab = !quotation && effectivePay === 'credit' &&
    (customer?.kind === 'existing' ? customer.customer.billing === 'tab' : customer?.fields?.billing === 'tab')

  const productList = products || []
  const customerList = customers || []
  const filteredCustomers = customerList.filter((c) => {
    const t = profileQuery.trim().toLowerCase()
    if (!t) return true
    return (c.name || '').toLowerCase().includes(t) || (c.phone || '').includes(t)
  })

  const addProduct = (p) => {
    const pieceLine = lines.find((l) => l.productId === p.id && !l.asPack)
    if (pieceLine) {
      setLines(lines.map((l) => (l === pieceLine ? { ...l, qty: String((wholeQty(l.qty).value || 0) + 1) } : l)))
      return
    }
    setLines([...lines, {
      key: nextKey++, productId: p.id, description: p.name, qty: '1',
      unitPrice: String(p.price), vatExempt: p.vat_exempt, onHand: p.on_hand,
      unit: p.unit, piecePrice: p.price, packSize: p.pack_size || 1, packLabel: p.pack_label || 'pack', asPack: false,
    }])
  }

  const togglePack = (key) => {
    setLines(lines.map((l) => {
      if (l.key !== key) return l
      const next = !l.asPack
      const price = next ? String(l.piecePrice * (l.packSize || 1)) : String(l.piecePrice)
      return { ...l, asPack: next, unitPrice: price }
    }))
  }

  const bump = (key, delta) => {
    setLines(lines.map((l) => {
      if (l.key !== key) return l
      const v = (wholeQty(l.qty).value || 0) + delta
      if (v < 1) return l
      return { ...l, qty: String(v) }
    }))
  }

  const removeLine = (key) => setLines(lines.filter((l) => l.key !== key))

  const checkCustomer = () => {
    const e = {}
    if (!customer) e.customer = 'Pick a customer, add a new one, or choose Walk-in.'
    if (customer?.kind === 'new') {
      if (textError(customer.fields.name, 'Name', { min: 2 })) e.name = 'Name is required.'
      const ph = (customer.fields.phone || '').trim()
      if (ph) {
        // basic phone check
      }
    }
    setErrors(e)
    return !Object.keys(e).length
  }

  const checkItems = () => {
    const e = {}
    if (!lines.length) e.lines = 'Add at least one item.'
    for (const l of parsed) {
      if (l.q.error) e[`qty${l.key}`] = l.q.error
      if (l.p.error) e[`price${l.key}`] = l.p.error
    }
    if (Object.keys(stockProblems).length) e.stock = 'Some items are over the stock on hand.'
    setErrors(e)
    return !Object.keys(e).length
  }

  const checkPayment = () => {
    if (quotation) return true
    const e = {}
    if (effectivePay === 'now') {
      if (amount.error) e.amount = amount.error
      else if (amount.value < totals.total) e.amount = `Paid now must cover the total of ${kes(totals.total)}. For less, choose On credit.`
      if (pay.method === 'mpesa' && !pay.reference.trim()) e.reference = 'Enter the M-Pesa code from the message, for example TKB7XY12AB.'
    }
    setErrors((prev) => ({ ...prev, ...e }))
    return !Object.keys(e).length
  }

  const check = () => {
    const e = {}
    if (!customer) e.customer = 'Pick a customer, add a new one, or choose Walk-in.'
    if (customer?.kind === 'new' && textError(customer.fields.name, 'Name', { min: 2 })) e.name = 'Customer name is required.'
    if (!lines.length) e.lines = 'Add at least one item.'
    for (const l of parsed) {
      if (l.q.error) e[`qty${l.key}`] = l.q.error
      if (l.p.error) e[`price${l.key}`] = l.p.error
    }
    if (Object.keys(stockProblems).length) e.stock = 'Some items are over the stock on hand.'
    if (!quotation && effectivePay === 'now') {
      if (amount.error) e.amount = amount.error
      else if (amount.value < totals.total) e.amount = `Paid now must cover the total of ${kes(totals.total)}. For less, choose On credit.`
      if (pay.method === 'mpesa' && !pay.reference.trim()) e.reference = 'Enter the M-Pesa code from the message, for example TKB7XY12AB.'
    }
    setErrors(e)
    return !Object.keys(e).length
  }

  const customerBody = () => {
    if (customer.kind === 'walkin') return { walk_in: true }
    if (customer.kind === 'existing') return { customer_id: customer.customer.id }
    const f = customer.fields
    return { new_customer: { name: f.name, phone: f.phone, email: f.email, billing: f.billing } }
  }

  const save = async () => {
    if (!check()) return
    setBusy(true)
    setError(null)
    try {
      const items = parsed.map((l) =>
        l.productId
          ? { product_id: l.productId, qty: l.q.value, unit_price: l.p.value, description: l.description }
          : { description: l.description, qty: l.q.value, unit_price: l.p.value, vat_exempt: l.vatExempt },
      )
      if (quotation) {
        const doc = await post('/quotations/', { ...customerBody(), items, with_vat: withVat, valid_until: validUntil || undefined, lead_id: lead?.id })
        setResult({ quotation: doc })
      } else {
        const body = { ...customerBody(), items, with_vat: withVat, due_on: effectivePay === 'credit' && dueOn ? dueOn : undefined }
        if (effectivePay === 'now') {
          body.paid_now = { amount: amount.value, method: pay.method, reference: pay.reference.trim(), overpay: pay.overpay }
          body.receipt = pay.receipt
        }
        setResult(await post('/sales/', body, { 'Idempotency-Key': saveKey }))
      }
      setWizard(4)
      window.scrollTo(0, 0)
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }

  const setMethod = (method) => {
    setPay({ ...pay, method })
    rememberChoice('payment.method', method)
  }

  const reset = () => {
    setCustomer(quotation ? null : { kind: 'walkin' }); setLines([])
    setPay({ method: lastChoice('payment.method', 'mpesa'), amount: '', reference: '', overpay: 'refund', receipt: false })
    setPayMode('now'); setDueOn(''); setValidUntil(''); setResult(null); setErrors({}); setWizard(0); setError(null); setSaveKey(newKey()); setWithVat(false)
    setShowProfiles(false); setProfileQuery(''); setNewCust(false)
  }

  const steps = quotation ? ['Customer', 'Items', 'Details', 'Review'] : ['Customer', 'Items', 'Payment', 'Review']

  if (wizard === 4 && result) {
    const doc = result.quotation || result.invoice
    return (
      <>
        <PageHeader title={quotation ? 'Quotation saved' : result.on_tab ? 'Added to the tab' : 'Sale saved'} />
        <div className="grid max-w-[720px] gap-5">
          {result.alert ? <Notice tone="warn">{result.alert}</Notice> : null}
          {result.on_tab ? (
            <Card className="grid gap-3">
              <p className="m-0">The items are on {result.customer.name}'s tab. Stock is already taken off. Print the invoice from their page whenever you want.</p>
              <ButtonLink to={`/customers/${result.customer.id}`} variant="primary">Open {result.customer.name}</ButtonLink>
            </Card>
          ) : null}
          {doc ? (
            <Card className="grid gap-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <Link to={`/documents/${doc.id}`} className="font-display text-[20px] font-bold text-navy underline">{doc.number}</Link>
                <span className="text-muted">{doc.customer.name}</span>
              </div>
              <Band label={quotation ? 'Total (KES)' : doc.balance > 0 ? 'Total due' : 'Paid in full'} amount={doc.total} />
              {result.overpaid > 0 ? <Notice tone="info">Extra paid: {kes(result.overpaid)}. {pay.overpay === 'refund' ? 'Give it back to the customer now.' : 'Kept as credit for their next invoice.'}</Notice> : null}
              <Share doc={doc} />
            </Card>
          ) : null}
          {result.receipt ? (
            <Card className="grid gap-3">
              <h2 className="text-[18px]">Receipt {result.receipt.number}</h2>
              <Share doc={result.receipt} />
            </Card>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button onClick={reset}>{quotation ? 'New quotation' : 'Record another sale'}</Button>
            <ButtonLink to="/">Back to Home</ButtonLink>
          </div>
        </div>
      </>
    )
  }

  const progress = (
    <div className="mb-6 flex items-center gap-2" aria-label="Progress">
      {steps.map((s, i) => (
        <div key={s} className="flex items-center gap-2">
          <span className={`grid size-8 place-items-center rounded-full text-[13px] font-bold ${i === wizard ? 'bg-navy text-white' : i < wizard ? 'bg-blue text-white' : 'bg-paper text-muted border border-line'}`}>{i + 1}</span>
          <span className={`hidden text-[13px] font-bold sm:inline ${i === wizard ? 'text-navy' : 'text-muted'}`}>{s}</span>
          {i < steps.length - 1 ? <span className="mx-1 h-px w-6 bg-line sm:w-10" /> : null}
        </div>
      ))}
    </div>
  )

  const nav = (
    <div className="mt-6 mb-24 flex flex-wrap items-center justify-between gap-3 lg:mb-0">
      {wizard > 0 ? <Button variant="secondary" onClick={() => setWizard(wizard - 1)}>Back</Button> : <span />}
      {wizard < steps.length - 1 ? (
        <Button onClick={() => {
          if (wizard === 0 && !checkCustomer()) return
          if (wizard === 1 && !checkItems()) return
          if (wizard === 2 && !checkPayment()) return
          setWizard(wizard + 1)
          window.scrollTo(0, 0)
        }}>Next</Button>
      ) : (
        <Button onClick={save} loading={busy}>{quotation ? 'Save quotation' : 'Save sale'}</Button>
      )}
    </div>
  )

  return (
    <>
      <PageHeader title={quotation ? 'New quotation' : 'Record a sale'}>
        {quotation ? 'Prices for the customer to approve. Stock is not touched until it becomes an invoice.' : 'Pick the customer, add items, then save. Stock comes off when you save.'}
      </PageHeader>
      <ErrorBox error={error} />
      {lead ? <Notice tone="info">From website lead: {lead.name}. They asked for: {lead.needs}</Notice> : null}

      {progress}

      {wizard === 0 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">1. Customer</h2>
          <div className="grid grid-cols-2 gap-3">
            <button type="button" onClick={() => { setCustomer({ kind: 'walkin' }); setShowProfiles(false) }} className={`flex min-h-16 items-center justify-center rounded-[var(--radius-control)] border-2 px-4 py-3 text-[15px] font-bold ${customer?.kind === 'walkin' && !showProfiles ? 'border-navy bg-navy text-white' : 'border-line bg-white text-navy hover:border-navy'}`}>
              Walk-in customer
            </button>
            <button type="button" onClick={() => { setShowProfiles(true); if (customer?.kind === 'walkin') setCustomer(null) }} className={`flex min-h-16 items-center justify-center rounded-[var(--radius-control)] border-2 px-4 py-3 text-[15px] font-bold ${showProfiles ? 'border-navy bg-navy text-white' : 'border-line bg-white text-navy hover:border-navy'}`}>
              Profile customer
            </button>
          </div>

          {customer?.kind === 'walkin' && !showProfiles && (
            <div className="rounded-[var(--radius-control)] border border-navy bg-paper px-4 py-3 text-[15px] font-bold">Walk-in: pays now, no account kept.</div>
          )}

          {customer?.kind === 'existing' && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-control)] border border-navy bg-paper px-4 py-3">
              <div>
                <div className="font-bold">{customer.customer.name}</div>
                <div className="text-sm text-muted">{customer.customer.phone || customer.customer.email || 'No contact saved'}</div>
              </div>
              <Button variant="secondary" onClick={() => setCustomer(null)}>Change</Button>
            </div>
          )}

          {customer?.kind === 'new' && (
            <div className="grid gap-3 rounded-[var(--radius-control)] border border-line bg-white p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-[17px]">New customer</h3>
                <Button variant="quiet" onClick={() => setCustomer(null)}>Cancel</Button>
              </div>
              <Field label="Name" error={errors.name}>
                {(p) => <Input {...p} value={newCustFields.name} onChange={(e) => setNewCustFields({ ...newCustFields, name: e.target.value })} autoComplete="off" maxLength={160} />}
              </Field>
              <Field label="Phone" optional>
                {(p) => <Input {...p} type="tel" inputMode="tel" value={newCustFields.phone} onChange={(e) => setNewCustFields({ ...newCustFields, phone: e.target.value })} />}
              </Field>
              <Button variant="secondary" onClick={() => {
                if (!newCustFields.name.trim()) { setErrors({ name: 'Name is required.' }); return }
                setCustomer({ kind: 'new', fields: { ...newCustFields, billing: newCustFields.billing || 'per_sale' } })
                setNewCust(false)
              }}>Use this customer</Button>
            </div>
          )}

          {showProfiles && customer?.kind !== 'existing' && customer?.kind !== 'new' && (
            <div className="grid gap-3">
              <Input type="search" placeholder="Search (optional)" value={profileQuery} onChange={(e) => setProfileQuery(e.target.value)} />
              <div className="grid grid-cols-2 gap-3">
                {filteredCustomers.map((c) => (
                  <button key={c.id} type="button" onClick={() => { setCustomer({ kind: 'existing', customer: c }); setShowProfiles(false) }} className="flex min-h-16 w-full items-center justify-between gap-3 rounded-[var(--radius-control)] border-2 border-line bg-white px-4 py-3 text-left hover:border-blue hover:bg-pale">
                    <span className="min-w-0"><span className="block truncate font-bold">{c.name}</span><span className="text-sm text-muted">{c.phone || c.email || 'No contact saved'}</span></span>
                    {c.balance?.balance > 0 ? <span className="text-sm font-bold tnum text-warn">Owes {kes(c.balance.balance)}</span> : null}
                  </button>
                ))}
                {!filteredCustomers.length ? <p className="m-0 text-muted">No customer matches.</p> : null}
              </div>
              <Button variant="secondary" onClick={() => { setNewCust(true); setNewCustFields({ name: profileQuery.trim(), phone: '', email: '', billing: 'per_sale' }) }}>Add new customer</Button>
            </div>
          )}

          {newCust && (
            <div className="grid gap-3 rounded-[var(--radius-control)] border border-line bg-white p-4">
              <h3 className="text-[17px]">New customer</h3>
              <Field label="Name">
                {(p) => <Input {...p} value={newCustFields.name} onChange={(e) => setNewCustFields({ ...newCustFields, name: e.target.value })} autoComplete="off" maxLength={160} />}
              </Field>
              <Field label="Phone" optional>
                {(p) => <Input {...p} type="tel" inputMode="tel" value={newCustFields.phone} onChange={(e) => setNewCustFields({ ...newCustFields, phone: e.target.value })} />}
              </Field>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => {
                  if (!newCustFields.name.trim()) return
                  setCustomer({ kind: 'new', fields: { ...newCustFields, billing: 'per_sale' } })
                  setNewCust(false)
                }}>Use this customer</Button>
                <Button variant="quiet" onClick={() => setNewCust(false)}>Cancel</Button>
              </div>
            </div>
          )}

          {errors.customer ? <p className="m-0 text-danger">{errors.customer}</p> : null}
        </Card>
      )}

      {wizard === 1 && (
        <div className="grid gap-6">
          <Card className="grid gap-4">
            <h2 className="text-[18px]">2. Items</h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {productList.filter((p) => p.active).map((p) => (
                <button key={p.id} type="button" onClick={() => addProduct(p)} disabled={p.on_hand <= 0} className="flex min-h-[96px] flex-col items-center justify-center gap-1 rounded-[var(--radius-control)] border border-line bg-white p-3 text-center hover:border-blue hover:bg-pale disabled:cursor-not-allowed disabled:opacity-55">
                  <span className="font-bold">{p.name}</span>
                  <span className="text-sm text-muted">{kes(p.price)} per {p.unit}</span>
                  <span className="text-xs text-muted">{p.on_hand} left</span>
                </button>
              ))}
            </div>
            {errors.lines ? <p className="m-0 text-danger">{errors.lines}</p> : null}
            {errors.stock ? <p className="m-0 text-danger">{errors.stock}</p> : null}
          </Card>

          {lines.length ? (
            <Card className="grid gap-3">
              <h2 className="text-[18px]">Cart</h2>
              <ul className="grid gap-2">
                {parsed.map((l) => (
                  <li key={l.key} className="flex items-center justify-between gap-3 rounded-[var(--radius-control)] border border-line p-3">
                    <div className="min-w-0 flex-1">
                      <div className="font-bold">{l.description}</div>
                      <div className="text-sm text-muted">{l.asPack ? 'Pack' : 'Piece'} · {kes(l.p.value)} each</div>
                    </div>
                    <div className="flex items-center gap-2">
                      {l.productId && (l.packSize || 1) > 1 ? (
                        <Button variant="quiet" onClick={() => togglePack(l.key)}>{l.asPack ? 'Pack' : 'Piece'}</Button>
                      ) : null}
                      <button type="button" onClick={() => bump(l.key, -1)} className="grid size-9 place-items-center rounded-[var(--radius-control)] border border-line bg-white text-[18px] font-bold">-</button>
                      <span className="min-w-[2ch] text-center font-bold tnum">{l.qty}</span>
                      <button type="button" onClick={() => bump(l.key, 1)} className="grid size-9 place-items-center rounded-[var(--radius-control)] border border-line bg-white text-[18px] font-bold">+</button>
                      <Button variant="quiet" onClick={() => removeLine(l.key)}>Remove</Button>
                    </div>
                  </li>
                ))}
              </ul>
              <div className="flex items-center justify-between">
                <Check label={`Add VAT (${percent}%)`} hint="Tick when the customer asks for an eTIMS invoice." checked={withVat} onChange={setWithVat} />
              </div>
              <TotalsRows rows={[['Subtotal', totals.subtotal], totals.showVat && [`VAT (${percent}%)`, totals.vat]]} />
              <Band label="Total" amount={totals.total} sub={`${lines.length} ${lines.length === 1 ? 'line' : 'lines'}`} />
            </Card>
          ) : null}

          {/* floating cart bar */}
          {lines.length ? (
            <div className="fixed inset-x-0 bottom-16 z-30 mx-auto flex max-w-[480px] items-center justify-between gap-3 rounded-t-[var(--radius-control)] border border-line bg-navy px-4 py-3 text-white shadow-lg lg:bottom-0">
              <div>
                <div className="text-[12px] font-bold uppercase tracking-[0.1em] text-white/70">{lines.length} item{lines.length === 1 ? '' : 's'}</div>
                <div className="font-display text-[20px] font-bold text-[var(--color-gold-bright)] tnum">{kes(totals.total)}</div>
              </div>
              <Button onClick={() => { if (checkItems()) { setWizard(2); window.scrollTo(0, 0) } }}>Continue</Button>
            </div>
          ) : null}
        </div>
      )}

      {wizard === 2 && (
        quotation ? (
          <Card className="grid gap-4">
            <h2 className="text-[18px]">3. Valid until</h2>
            <Field label="Valid until" optional hint="Leave empty to use the default from Settings.">
              {(p) => <Input {...p} type="date" min={todayIso()} value={validUntil} onChange={(e) => setValidUntil(e.target.value)} />}
            </Field>
          </Card>
        ) : (
          <Card className="grid gap-4">
            <h2 className="text-[18px]">3. Payment</h2>
            <Choice
              label="Payment"
              value={effectivePay}
              onChange={setPayMode}
              options={[{ value: 'now', label: 'Paid now' }, { value: 'credit', label: 'On credit', disabled: isWalkIn }]}
            />
            {effectivePay === 'now' ? (
              <div className="grid gap-4">
                <Choice label="Method" value={pay.method} onChange={setMethod} options={[{ value: 'mpesa', label: 'M-Pesa' }, { value: 'cash', label: 'Cash' }, { value: 'bank', label: 'Bank' }]} />
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Amount received (KES)" hint={`Whole shillings. The total is ${kes(totals.total)}.`} error={errors.amount}>
                    {(p) => <Input {...p} inputMode="numeric" placeholder={String(totals.total)} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />}
                  </Field>
                  <Field label={pay.method === 'mpesa' ? 'M-Pesa code' : 'Reference'} optional={pay.method !== 'mpesa'} hint={pay.method === 'mpesa' ? 'From the M-Pesa message. Example: TKB7XY12AB.' : 'Cheque or slip number, if any.'} error={errors.reference}>
                    {(p) => <Input {...p} value={pay.reference} maxLength={60} autoCapitalize="characters" onChange={(e) => setPay({ ...pay, reference: e.target.value })} />}
                  </Field>
                </div>
                {overpaid > 0 ? (
                  <div className="grid gap-2">
                    <span className="font-bold">They paid {kes(overpaid)} more than the total.</span>
                    <Choice label="Extra money" value={pay.overpay} onChange={(v) => setPay({ ...pay, overpay: v })} options={[{ value: 'refund', label: 'Refund it now' }, { value: 'credit', label: 'Keep as credit' }]} />
                  </div>
                ) : null}
                <Check label="Customer wants a receipt" checked={pay.receipt} onChange={(v) => setPay({ ...pay, receipt: v })} />
              </div>
            ) : (
              <div className="grid gap-4">
                {onTab ? <Notice tone="info">This customer has a running tab. The items go on the tab; print the invoice from their page when you are ready.</Notice> : null}
                {!onTab ? (
                  <Field label="Due date" optional hint="Leave empty to use their usual payment terms.">
                    {(p) => <Input {...p} type="date" min={todayIso()} value={dueOn} onChange={(e) => setDueOn(e.target.value)} />}
                  </Field>
                ) : null}
              </div>
            )}
          </Card>
        )
      )}

      {wizard === 3 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">4. Review</h2>
          <div className="grid gap-2">
            <div className="text-sm text-muted">Customer: {customer?.kind === 'walkin' ? 'Walk-in' : customer?.kind === 'existing' ? customer.customer.name : customer?.fields?.name}</div>
            <div className="text-sm text-muted">{lines.length} line{lines.length === 1 ? '' : 's'}</div>
          </div>
          <TotalsRows rows={[['Subtotal', totals.subtotal], totals.showVat && [`VAT (${percent}%)`, totals.vat]]} />
          <Band label="Total" amount={totals.total} />
          <Notice tone="info">
            {quotation
              ? 'Save the quotation?'
              : effectivePay === 'now'
                ? `Save the sale, record ${kes(amount.value || 0)} by ${pay.method === 'mpesa' ? 'M-Pesa' : pay.method === 'cash' ? 'cash' : 'bank'}, and take items off stock?`
                : onTab ? 'Add these items to the tab and take them off stock?' : 'Issue an invoice on credit and take items off stock?'}
          </Notice>
          {Object.keys(errors).length ? <p className="m-0 text-sm text-danger">Fix the fields marked in red first.</p> : null}
        </Card>
      )}

      {nav}
    </>
  )
}
