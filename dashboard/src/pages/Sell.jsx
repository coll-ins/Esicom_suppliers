import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Share from '../components/Share'
import {
  Band, Button, ButtonLink, Card, Check, Choice, ErrorBox, Field, Input, Notice, PageHeader, TotalsRows, todayIso, useLoad,
} from '../components/ui'
import { get, newKey, post, productPhotoUrl } from '../lib/api'
import { useAuth } from '../lib/auth'
import { kes, saleTotals } from '../lib/money'
import { lastChoice, rememberChoice } from '../lib/prefs'
import { stockError, textError, wholeKes, wholeQty } from '../lib/validate'

let nextKey = 1


export default function Sell({ mode }) {
  const quotation = mode === 'quotation'
  const lastStep = quotation ? 4 : 5
  const { me } = useAuth()
  const percent = me.vat_percent
  const [withVat, setWithVat] = useState(false)
  const [params] = useSearchParams()
  const leadId = params.get('lead')
  const [products] = useLoad(() => get('/products/'))
  const [services] = useLoad(() => get('/services/'))
  const [customers] = useLoad(() => get('/customers/'))
  const [itemTab, setItemTab] = useState('products')
  const [customer, setCustomer] = useState(null)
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
  const touchStart = useRef(null)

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
  const isPaidNow = effectivePay === 'now' || effectivePay === 'part'
  const amount = wholeKes(pay.amount, 'Amount paid', { min: 1 })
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
      // Already picked. Quantity changes happen in the Cart card.
      return
    }
    setLines([...lines, {
      key: nextKey++, productId: p.id, description: p.name, qty: '1',
      unitPrice: String(p.price), vatExempt: p.vat_exempt, onHand: p.on_hand,
      unit: p.unit, piecePrice: p.price, packSize: p.pack_size || 1, packLabel: p.pack_label || 'pack', asPack: false,
    }])
  }

  const addService = (s) => {
    const existing = lines.find((l) => !l.productId && l.description === s.name)
    if (existing) return
    setLines([...lines, {
      key: nextKey++, productId: null, description: s.name, qty: '1',
      unitPrice: String(s.price), vatExempt: false, onHand: null,
      unit: s.unit,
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
    if (isPaidNow) {
      if (amount.error) e.amount = amount.error
      else if (effectivePay === 'now' && amount.value < totals.total) e.amount = `Paid now must cover the total of ${kes(totals.total)}. For less, choose Part payment.`
      else if (effectivePay === 'part' && amount.value >= totals.total) e.amount = `Part payment must be less than the total of ${kes(totals.total)}.`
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
    if (!quotation && isPaidNow) {
      if (amount.error) e.amount = amount.error
      else if (effectivePay === 'now' && amount.value < totals.total) e.amount = `Paid now must cover the total of ${kes(totals.total)}. For less, choose Part payment.`
      else if (effectivePay === 'part' && amount.value >= totals.total) e.amount = `Part payment must be less than the total of ${kes(totals.total)}.`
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
        if (isPaidNow) {
          body.paid_now = { amount: amount.value, method: pay.method, reference: pay.reference.trim(), overpay: pay.overpay }
          body.receipt = pay.receipt
        }
        setResult(await post('/sales/', body, { 'Idempotency-Key': saveKey }))
      }
      setWizard(lastStep + 1)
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
    setCustomer(null); setLines([])
    setPay({ method: lastChoice('payment.method', 'mpesa'), amount: '', reference: '', overpay: 'refund', receipt: false })
    setPayMode('now'); setDueOn(''); setValidUntil(''); setResult(null); setErrors({}); setWizard(0); setError(null); setSaveKey(newKey()); setWithVat(false)
    setProfileQuery(''); setNewCust(false)
  }

  const steps = quotation ? ['Customer', 'Items', 'Cart', 'Review'] : ['Customer', 'Items', 'Cart', 'Payment', 'Review']

  if (wizard === lastStep + 1 && result) {
    const doc = result.quotation || result.invoice
    return (
      <>
        <PageHeader title={<span className="inline-flex items-center gap-3"><span className="saved-check grid size-10 shrink-0 place-items-center rounded-full bg-navy text-white sm:size-12" aria-hidden="true"><svg viewBox="0 0 24 24" className="size-6 sm:size-7" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg></span>{quotation ? 'Quotation saved' : result.on_tab ? 'Added to the tab' : 'Sale saved'}</span>} />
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
            <Button onClick={reset} arrow="right">{quotation ? 'New quotation' : 'Record another sale'}</Button>
            <ButtonLink to="/">Back to Home</ButtonLink>
          </div>
        </div>
      </>
    )
  }

  // Wizard steps: 0 choose customer type, 1 pick profile customer, 2 items, 3 cart, 4 payment (sale) or review (quotation), 5 review (sale), last + 1 saved.
  const stepIndex = wizard <= 1 ? 0 : wizard - 1
  const go = (n) => { setWizard(n); window.scrollTo(0, 0) }
  const pickWalkIn = () => { setCustomer({ kind: 'walkin' }); setErrors({}); go(2) }
  const pickCustomer = (c) => { setCustomer({ kind: 'existing', customer: c }); setErrors({}); go(2) }
  const goBack = () => {
    if (wizard === 1) return go(0)
    if (wizard === 2) return go(customer && customer.kind !== 'walkin' ? 1 : 0)
    go(wizard - 1)
  }
  const nextStep = () => {
    if ((wizard === 2 || wizard === 3) && !checkItems()) return
    if (!quotation && wizard === 4 && !checkPayment()) return
    go(wizard + 1)
  }
  // Swipe left for the next step, right for the step before.
  const onTouchStart = (e) => { const t = e.touches[0]; touchStart.current = { x: t.clientX, y: t.clientY } }
  const onTouchEnd = (e) => {
    const s = touchStart.current
    touchStart.current = null
    if (!s || busy || wizard === 0 || wizard > lastStep) return
    const t = e.changedTouches[0]
    const dx = t.clientX - s.x
    const dy = t.clientY - s.y
    if (Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy) * 1.6) return
    if (dx < 0) { if (wizard < lastStep) nextStep() } else goBack()
  }

  const selectedQty = (p) => {
    const l = lines.find((x) => x.productId === p.id && !x.asPack)
    return l ? wholeQty(l.qty).value || 0 : 0
  }

  const cartCard = (heading) => (
    <Card className="grid gap-3">
      <h2 className="text-[18px]">{heading}</h2>
      <ul className="grid gap-2">
        {parsed.map((l) => (
          <li key={l.key} className="grid gap-2 rounded-[var(--radius-control)] border border-line p-3 sm:flex sm:items-center sm:justify-between sm:gap-3">
            <div className="min-w-0 flex-1">
              <div className="font-bold">{l.description}</div>
              <div className="text-sm text-muted">{l.asPack ? 'Pack' : 'Piece'} · {kes(l.p.value)} each</div>
              {!l.productId ? (
                <div className="mt-2 grid gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-muted">Price (KES)</span>
                    <input
                      type="text"
                      inputMode="numeric"
                      value={l.unitPrice}
                      onChange={(e) => setLines(lines.map((x) => (x.key === l.key ? { ...x, unitPrice: e.target.value.replace(/[^0-9]/g, '') } : x)))}
                      className="w-24 rounded-[var(--radius-control)] border border-line bg-white px-2 py-1 text-sm font-bold tnum"
                      aria-label={`Price for ${l.description}`}
                    />
                  </div>
                  {/binding/i.test(l.description) ? (
                    <div className="flex flex-wrap gap-1.5">
                      {[150, 200, 250, 300].map((v) => (
                        <button key={v} type="button" onClick={() => setLines(lines.map((x) => (x.key === l.key ? { ...x, unitPrice: String(v) } : x)))} className="rounded-full border border-navy/25 bg-white px-2.5 py-1 text-xs font-bold text-navy hover:bg-pale">{v}</button>
                      ))}
                    </div>
                  ) : null}
                  {/lamination/i.test(l.description) ? (
                    <div className="flex flex-wrap gap-1.5">
                      {[50, 100, 150, 200].map((v) => (
                        <button key={v} type="button" onClick={() => setLines(lines.map((x) => (x.key === l.key ? { ...x, unitPrice: String(v) } : x)))} className="rounded-full border border-navy/25 bg-white px-2.5 py-1 text-xs font-bold text-navy hover:bg-pale">{v}</button>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {l.productId && (l.packSize || 1) > 1 ? (
                <Button variant="quiet" onClick={() => togglePack(l.key)}>{l.asPack ? 'Pack' : 'Piece'}</Button>
              ) : null}
              <button type="button" onClick={() => bump(l.key, -1)} aria-label={`One less ${l.description}`} className="grid size-11 place-items-center rounded-[var(--radius-control)] border border-line bg-white text-[20px] font-bold">−</button>
              <span className="min-w-[2ch] text-center font-bold tnum">{l.qty}</span>
              <button type="button" onClick={() => bump(l.key, 1)} aria-label={`One more ${l.description}`} className="grid size-11 place-items-center rounded-[var(--radius-control)] border border-line bg-white text-[20px] font-bold">+</button>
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
  )

  const reviewCard = (heading) => (
    <Card className="grid gap-4">
      <h2 className="text-[18px]">{heading}</h2>
      {quotation ? (
        <Field label="Valid until" optional hint="Leave empty to use the default from Settings.">
          {(p) => <Input {...p} type="date" min={todayIso()} value={validUntil} onChange={(e) => setValidUntil(e.target.value)} />}
        </Field>
      ) : null}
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
  )

  const progress = (
    <div className="mb-6 grid gap-2" aria-label={`Progress: step ${stepIndex + 1} of ${steps.length}`}>
      <div className="flex items-center gap-1 sm:gap-2">
        {steps.map((s, i) => (
          <div key={s} className="flex items-center gap-1 sm:gap-2">
            <span className={`grid size-8 shrink-0 place-items-center rounded-full text-[13px] font-bold ${i === stepIndex ? 'hop bg-navy text-white ring-2 ring-blue/30 ring-offset-2' : i < stepIndex ? 'bg-blue text-white' : 'bg-paper text-muted border border-line'}`}>{i + 1}</span>
            <span className={`hidden text-[13px] font-bold lg:inline ${i === stepIndex ? 'text-navy' : 'text-muted'}`}>{s}</span>
            {i < steps.length - 1 ? <span className={`mx-0.5 h-px w-4 shrink-0 sm:w-8 lg:w-10 ${i < stepIndex ? 'bg-blue' : 'bg-line'}`} /> : null}
          </div>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <span className="h-1 flex-1 overflow-hidden rounded-full bg-pale"><span className="block h-full rounded-full bg-blue transition-[width] duration-300 ease-[var(--ease-soft)]" style={{ width: `${(stepIndex / (steps.length - 1)) * 100}%` }} /></span>
        <span className="text-xs font-bold text-muted tnum lg:hidden">Step {stepIndex + 1} of {steps.length}</span>
      </div>
    </div>
  )

  const nav = wizard === 0 ? null : (
    <div className="mt-6 mb-24 flex flex-wrap items-center justify-between gap-3 lg:mb-0">
      <Button variant="secondary" onClick={goBack} arrow="left" className="min-h-12 flex-1 sm:flex-none">Back</Button>
      {wizard === 1 ? null : wizard < lastStep ? (
        <Button onClick={nextStep} arrow="right" className="min-h-12 flex-1 sm:flex-none">Next</Button>
      ) : (
        <Button onClick={save} loading={busy} arrow="right" className="min-h-12 flex-1 sm:flex-none">{quotation ? 'Save quotation' : 'Save sale'}</Button>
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

      <div onTouchStart={onTouchStart} onTouchEnd={onTouchEnd}>
      {progress}

      {wizard === 0 && (
        <div className="grid gap-5">
          <div className="grid max-w-xl grid-cols-2 gap-3 sm:gap-4">
            <button type="button" onClick={pickWalkIn} className="flex aspect-square flex-col justify-between gap-2 rounded-[var(--radius-card)] border-2 border-navy/20 bg-white p-3 text-left transition-colors duration-150 hover:border-blue hover:bg-pale sm:gap-3 sm:p-5">
              <span className="hidden size-10 place-items-center rounded-full bg-navy text-white sm:grid sm:size-12" aria-hidden="true">
                <svg viewBox="0 0 24 24" className="size-5 sm:size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></svg>
              </span>
              <span>
                <span className="block font-display text-[17px] font-bold leading-tight text-navy sm:text-[22px]">Walk-in customer</span>
                <span className="mt-1 block text-[11px] leading-snug text-muted sm:text-sm">Pays now. No account kept. Goes straight to items.</span>
              </span>
            </button>
            <button type="button" onClick={() => { setNewCust(false); go(1) }} className="flex aspect-square flex-col justify-between gap-2 rounded-[var(--radius-card)] border-2 border-navy/20 bg-white p-3 text-left transition-colors duration-150 hover:border-blue hover:bg-pale sm:gap-3 sm:p-5">
              <span className="hidden size-10 place-items-center rounded-full border-2 border-navy bg-white text-navy sm:grid sm:size-12" aria-hidden="true">
                <svg viewBox="0 0 24 24" className="size-5 sm:size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="2.5" y="4.5" width="19" height="15" rx="2.5" /><circle cx="8.5" cy="11" r="2" /><path d="M5.5 16c.6-1.6 1.7-2.3 3-2.3s2.4.7 3 2.3" /><path d="M14.5 9.5H19M14.5 13H19" /></svg>
              </span>
              <span>
                <span className="block font-display text-[17px] font-bold leading-tight text-navy sm:text-[22px]">Profile customer</span>
                <span className="mt-1 block text-[11px] leading-snug text-muted sm:text-sm">Pick a saved customer, or add a new one.</span>
              </span>
            </button>
          </div>

          {customer ? (
            <div className="flex max-w-xl flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border-2 border-navy/15 bg-white p-4">
              <div className="min-w-0">
                <div className="text-[12px] font-bold uppercase tracking-[0.08em] text-muted">Chosen customer</div>
                <div className="truncate font-bold">{customer.kind === 'walkin' ? 'Walk-in customer' : customer.kind === 'existing' ? customer.customer.name : customer.fields?.name}</div>
                <div className="text-sm text-muted">{customer.kind === 'walkin' ? 'Pays now, no account kept.' : customer.kind === 'existing' ? (customer.customer.phone || customer.customer.email || 'No contact saved') : (customer.fields?.phone || 'New customer')}</div>
              </div>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => setCustomer(null)}>Change</Button>
                <Button onClick={() => go(2)} arrow="right">Continue</Button>
              </div>
            </div>
          ) : null}
          {errors.customer ? <p className="m-0 text-danger">{errors.customer}</p> : null}
        </div>
      )}

      {wizard === 1 && (
        <div className="grid max-w-2xl gap-4">
          {newCust ? (
            <Card className="grid gap-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[18px]">New customer</h2>
                <Button variant="quiet" onClick={() => { setNewCust(false); setErrors({}) }}>Back to list</Button>
              </div>
              <Field label="Name" error={errors.name}>
                {(p) => <Input {...p} value={newCustFields.name} onChange={(e) => setNewCustFields({ ...newCustFields, name: e.target.value })} autoComplete="off" maxLength={160} autoFocus />}
              </Field>
              <Field label="Phone" optional>
                {(p) => <Input {...p} type="tel" inputMode="tel" value={newCustFields.phone} onChange={(e) => setNewCustFields({ ...newCustFields, phone: e.target.value })} />}
              </Field>
              <Button onClick={() => {
                if (!newCustFields.name.trim()) { setErrors({ name: 'Name is required.' }); return }
                setErrors({})
                setCustomer({ kind: 'new', fields: { ...newCustFields, billing: 'per_sale' } })
                setNewCust(false)
                go(2)
              }}>Use this customer</Button>
            </Card>
          ) : (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="text-[20px] font-bold text-navy">Pick a profile customer</h2>
                  <p className="m-0 text-sm text-muted">Search by name or phone.</p>
                </div>
                <Button variant="secondary" onClick={() => { setErrors({}); setNewCustFields({ name: profileQuery.trim(), phone: '', email: '', billing: 'per_sale' }); setNewCust(true) }}>New customer</Button>
              </div>
              <Input type="search" placeholder="Search by name or phone" aria-label="Search customers" value={profileQuery} onChange={(e) => setProfileQuery(e.target.value)} autoFocus />
              {!customers ? <p className="m-0 text-muted">Loading customers…</p> : null}
              <ul className="grid gap-2.5">
                {filteredCustomers.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => pickCustomer(c)} className="brackets flex min-h-[64px] w-full items-center justify-between gap-3 rounded-[var(--radius-card)] border-2 border-navy/15 bg-white px-4 py-3 text-left transition-colors duration-150 hover:border-blue hover:bg-pale">
                      <span className="min-w-0">
                        <span className="block truncate text-[16px] font-bold text-navy">{c.name}</span>
                        <span className="block text-sm text-muted">{c.phone || c.email || 'No contact saved'}</span>
                      </span>
                      {c.balance?.balance > 0 ? <span className="shrink-0 rounded-full border border-gold/40 bg-gold-bg px-2 py-0.5 text-xs font-bold tnum text-warn">Owes {kes(c.balance.balance)}</span> : null}
                    </button>
                  </li>
                ))}
              </ul>
              {customers && !filteredCustomers.length ? <p className="m-0 text-muted">No customer matches. Press New customer to add them.</p> : null}
            </>
          )}
        </div>
      )}

      {wizard === 2 && (
        <div className="grid gap-6">
          <div className="grid gap-5">
            <h2 className="m-0 text-[20px] font-bold text-navy">2. Items</h2>
            <div className="flex gap-2" role="tablist" aria-label="Item type">
              <button type="button" role="tab" aria-selected={itemTab === 'products'} onClick={() => setItemTab('products')} className={`min-h-11 rounded-[var(--radius-control)] border px-4 text-[15px] font-bold ${itemTab === 'products' ? 'border-navy bg-navy text-white' : 'border-navy/25 bg-white text-navy'}`}>Products</button>
              <button type="button" role="tab" aria-selected={itemTab === 'services'} onClick={() => setItemTab('services')} className={`min-h-11 rounded-[var(--radius-control)] border px-4 text-[15px] font-bold ${itemTab === 'services' ? 'border-navy bg-navy text-white' : 'border-navy/25 bg-white text-navy'}`}>Services</button>
            </div>
            {itemTab === 'products' ? (
            <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-4">
              {productList.filter((p) => p.active).map((p) => {
                const picked = selectedQty(p)
                return (
                <button key={p.id} type="button" onClick={() => addProduct(p)} disabled={p.on_hand <= 0} className={`lift relative flex aspect-square flex-col justify-between gap-2 rounded-[var(--radius-card)] border-2 bg-white p-3 text-left transition-colors duration-150 hover:border-blue hover:bg-pale disabled:cursor-not-allowed disabled:opacity-55 sm:gap-3 sm:p-4 ${picked ? 'hop border-navy' : 'border-navy/20'}`}>
                  <span className={`plus ${picked ? 'is-on border-navy bg-navy text-white' : 'border-navy/30 bg-white text-navy'} absolute left-1.5 top-1.5 z-10 grid size-6 place-items-center rounded-full border`} aria-hidden="true">
                    <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M12 5v14M5 12h14" /></svg>
                  </span>
                  <span className="relative block min-h-0 w-full flex-1 overflow-hidden rounded-[calc(var(--radius-card)-6px)] border border-navy/10 bg-paper">
                    {picked ? <span className="absolute right-1.5 top-1.5 z-10 grid min-w-6 place-items-center rounded-full bg-navy px-1.5 py-0.5 text-[11px] font-bold leading-none text-white tnum">{picked}</span> : null}
                    {p.photo ? (
                      <img src={productPhotoUrl(p)} alt="" loading="lazy" className="size-full object-cover" />
                    ) : (
                      <span className="grid size-full place-items-center" aria-hidden="true">
                        <span className="hidden size-10 place-items-center rounded-full border-2 border-navy bg-white text-navy sm:grid sm:size-12">
                          <svg viewBox="0 0 24 24" className="size-5 sm:size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="8.5" cy="9.5" r="1.5" /><path d="M21 16l-5-5-9 9" /></svg>
                        </span>
                        <svg viewBox="0 0 24 24" className="size-7 text-muted sm:hidden" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="8.5" cy="9.5" r="1.5" /><path d="M21 16l-5-5-9 9" /></svg>
                      </span>
                    )}
                  </span>
                  <span className="grid shrink-0 gap-0.5">
                    <span className="line-clamp-2 font-display text-[14px] font-bold leading-tight text-navy sm:text-[16px]">{p.name}</span>
                    <span className="text-[12px] font-bold text-navy tnum sm:text-sm">{kes(p.price)} <span className="font-normal text-muted">per {p.unit}</span></span>
                    <span className={`text-[11px] font-bold sm:text-xs ${p.on_hand <= 0 ? 'text-danger' : p.on_hand <= p.reorder_level ? 'text-warn' : 'text-ok'}`}>{p.on_hand <= 0 ? 'Out of stock' : `${p.on_hand} left`}</span>
                  </span>
                </button>
                )
              })}
            </div>
            ) : (
            <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-4">
              {(services || []).filter((s) => s.active).map((s) => {
                const picked = lines.some((l) => !l.productId && l.description === s.name)
                return (
                <button key={s.id} type="button" onClick={() => addService(s)} className={`lift relative flex aspect-square flex-col justify-between gap-2 rounded-[var(--radius-card)] border-2 bg-white p-3 text-left transition-colors duration-150 hover:border-blue ${picked ? 'hop border-navy' : 'border-navy/20'}`}>
                  <span className={`plus ${picked ? 'is-on border-navy bg-navy text-white' : 'border-navy/30 bg-white text-navy'} absolute left-1.5 top-1.5 z-10 grid size-6 place-items-center rounded-full border`} aria-hidden="true">
                    <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M12 5v14M5 12h14" /></svg>
                  </span>
                  <span className="relative block min-h-0 w-full flex-1 overflow-hidden rounded-[calc(var(--radius-card)-6px)] border border-navy/10 bg-paper grid place-items-center" aria-hidden="true">
                    <span className="hidden size-10 place-items-center rounded-full border-2 border-navy bg-white text-navy sm:grid sm:size-12">
                      <svg viewBox="0 0 24 24" className="size-5 sm:size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2l3 7h7l-5.5 4 2 7-6.5-4.5L5.5 20l2-7L2 9h7z" /></svg>
                    </span>
                  </span>
                  <span className="grid shrink-0 gap-0.5">
                    <span className="line-clamp-2 font-display text-[14px] font-bold leading-tight text-navy sm:text-[16px]">{s.name}</span>
                    <span className="text-[12px] font-bold text-navy tnum sm:text-sm">{kes(s.price)} <span className="font-normal text-muted">per {s.unit}</span></span>
                    <span className="text-[11px] font-bold text-ok sm:text-xs">Service</span>
                  </span>
                </button>
                )
              })}
            </div>
            )}
            {errors.lines ? <p className="m-0 text-danger">{errors.lines}</p> : null}
            {errors.stock ? <p className="m-0 text-danger">{errors.stock}</p> : null}
          </div>

        </div>
      )}

      {wizard === 3 && (
        <div className="grid gap-3">
          {cartCard('3. Cart')}
          {errors.lines ? <p className="m-0 text-danger">{errors.lines}</p> : null}
          {errors.stock ? <p className="m-0 text-danger">{errors.stock}</p> : null}
        </div>
      )}

      {!quotation && wizard === 4 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">4. Payment</h2>
            <Choice
              label="Payment"
              value={effectivePay}
              onChange={setPayMode}
              options={[
                { value: 'now', label: 'Paid now' },
                { value: 'part', label: 'Part payment', disabled: isWalkIn },
                { value: 'credit', label: 'On credit', disabled: isWalkIn },
              ]}
            />
            {isPaidNow ? (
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
                {effectivePay === 'part' && amount.value !== undefined && amount.value < totals.total ? (
                  <p className="m-0 text-sm text-muted">Remaining after this payment: {kes(totals.total - amount.value)}.</p>
                ) : null}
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
      )}

      {wizard === lastStep && reviewCard(`${lastStep}. Review`)}

      {nav}
      </div>
    </>
  )
}
