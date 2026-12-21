import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button, ButtonLink, Card, Check, Choice, ErrorBox, Field, Input, Loading, PageHeader, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { can } from '../lib/permissions'
import { kes } from '../lib/money'

const BRANDING_ITEMS = ['T-shirts', 'Pens', 'Notebooks', 'Corporate branding sheet', 'Caps', 'Mugs', 'Bags', 'Banners', 'Stickers', 'Uniforms', 'Other']

const EMPTY_JOB = {
  customer: '',
  item_description: '',
  front_description: '',
  back_description: '',
  agreed_price: '',
  deposit: '',
  deposit_required: false,
  payment_method: 'cash',
  discount: '',
}

export default function BrandingNew() {
  const { me } = useAuth()
  const navigate = useNavigate()
  const [customers, custError] = useLoad(() => get('/customers/'))
  const [adding, setAdding] = useState(true)
  const [jobStep, setJobStep] = useState(1)
  const [form, setForm] = useState(EMPTY_JOB)
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [newCust, setNewCust] = useState(false)
  const [newCustFields, setNewCustFields] = useState({ name: '', phone: '', email: '', billing: 'per_sale' })
  const [profileQuery, setProfileQuery] = useState('')
  const [saved, setSaved] = useState(null)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const canDiscount = can(me, 'discount.give')

  const filteredCustomers = (customers || []).filter((c) => {
    const t = profileQuery.trim().toLowerCase()
    if (!t) return true
    return (c.name || '').toLowerCase().includes(t) || (c.phone || '').includes(t)
  })

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setSaveError(null)
    try {
      const payload = {
        item_description: form.item_description,
        front_description: form.front_description,
        back_description: form.back_description,
        agreed_price: Number(form.agreed_price || 0),
        deposit: Number(form.deposit || 0),
        discount: canDiscount ? Number(form.discount || 0) : 0,
        deposit_required: form.deposit_required,
        payment_method: form.payment_method,
      }
      if (form.customer === 'new' && form._newCustomer) {
        payload.new_customer = {
          name: form._newCustomer.name,
          phone: form._newCustomer.phone,
          email: form._newCustomer.email,
          billing: form._newCustomer.billing || 'per_sale',
        }
      } else {
        payload.customer_id = Number(form.customer)
      }
      const job = await post('/branding-jobs/', payload)
      setSaved(job)
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const reset = () => {
    setForm(EMPTY_JOB)
    setJobStep(1)
    setSaveError(null)
    setSaved(null)
    setNewCust(false)
    setProfileQuery('')
  }

  const steps = ['Customer', 'Item', 'Price', 'Details']

  if (saved) {
    return (
      <>
        <PageHeader title="Branding job saved">
          The job has been created. Open it from the branding list to add designs, costs and production.
        </PageHeader>
        <div className="grid max-w-[720px] gap-5">
          <Card className="grid gap-3">
            <h2 className="text-[18px]">{saved.number}: {saved.item_description}</h2>
            <p className="m-0 text-sm text-muted">Agreed price {kes(saved.agreed_price - saved.discount)}</p>
          </Card>
          <div className="flex flex-wrap gap-2">
            <Button onClick={reset} arrow="right">New branding job</Button>
            <ButtonLink to="/branding" variant="primary">Back to branding jobs</ButtonLink>
          </div>
        </div>
      </>
    )
  }

  const stepIndex = jobStep - 1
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
    </div>
  )

  return (
    <>
      <PageHeader title="New branding job">
        Pick the customer, the item, the agreed price, then the front and back descriptions.
      </PageHeader>
      <ErrorBox error={custError} />
      {!customers && !custError ? <Loading /> : null}
      {progress}
      <ErrorBox error={saveError} />

      {jobStep === 1 && (
        <div className="grid max-w-2xl gap-4">
          {newCust ? (
            <Card className="grid gap-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[18px]">New customer</h2>
                <Button variant="quiet" onClick={() => { setNewCust(false) }}>Back to list</Button>
              </div>
              <Field label="Name" required>
                {(p) => <Input {...p} value={newCustFields.name} onChange={(e) => setNewCustFields({ ...newCustFields, name: e.target.value })} autoFocus />}
              </Field>
              <Field label="Phone" optional>
                {(p) => <Input {...p} type="tel" value={newCustFields.phone} onChange={(e) => setNewCustFields({ ...newCustFields, phone: e.target.value })} />}
              </Field>
              <Button onClick={() => {
                if (!newCustFields.name.trim()) return
                setForm((prev) => ({ ...prev, customer: 'new', _newCustomer: { ...newCustFields } }))
                setNewCust(false)
                setJobStep(2)
              }}>Use this customer</Button>
            </Card>
          ) : (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="text-[20px] font-bold text-navy">Pick a customer</h2>
                  <p className="m-0 text-sm text-muted">Search by name or phone.</p>
                </div>
                <Button variant="secondary" onClick={() => { setNewCustFields({ name: profileQuery.trim(), phone: '', email: '', billing: 'per_sale' }); setNewCust(true) }}>New customer</Button>
              </div>
              <Input type="search" placeholder="Search by name or phone" value={profileQuery} onChange={(e) => setProfileQuery(e.target.value)} autoFocus />
              <ul className="grid gap-2.5">
                {filteredCustomers.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => { setForm({ ...form, customer: String(c.id) }); setJobStep(2) }} className="brackets flex min-h-[64px] w-full items-center justify-between gap-3 rounded-[var(--radius-card)] border-2 border-navy/15 bg-white px-4 py-3 text-left transition-colors duration-150 hover:border-blue hover:bg-pale">
                      <span className="min-w-0">
                        <span className="block truncate text-[16px] font-bold text-navy">{c.name}</span>
                        <span className="block text-sm text-muted">{c.phone || c.email || 'No contact saved'}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              {customers && !filteredCustomers.length ? <p className="m-0 text-muted">No customer matches. Press New customer to add them.</p> : null}
            </>
          )}
          <div className="flex justify-end gap-2">
            <ButtonLink to="/branding" variant="secondary">Cancel</ButtonLink>
          </div>
        </div>
      )}

      {jobStep === 2 && (
        <div className="grid gap-4">
          <div className="text-[15px] font-bold">What will be branded?</div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {BRANDING_ITEMS.map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setForm({ ...form, item_description: item === 'Other' ? '' : item })}
                className={`min-h-11 rounded-[var(--radius-control)] border px-3 py-2 text-left text-[14px] ${form.item_description === item || (item === 'Other' && !BRANDING_ITEMS.slice(0, -1).includes(form.item_description) && form.item_description) ? 'border-navy bg-paper font-bold' : 'border-line bg-white'}`}
              >
                {item}
              </button>
            ))}
          </div>
          {(form.item_description === '' || !BRANDING_ITEMS.slice(0, -1).includes(form.item_description)) ? (
            <Field label="Item description" hint="Type the item if it is not in the list above.">
              {(p) => <Input {...p} value={form.item_description} onChange={set('item_description')} maxLength={300} required />}
            </Field>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setJobStep(1)}>Back</Button>
            <Button type="button" onClick={() => setJobStep(3)} disabled={!form.item_description}>Next</Button>
          </div>
        </div>
      )}

      {jobStep === 3 && (
        <div className="grid gap-4 max-w-md">
          <Field label="Agreed price (KES)">
            {(p) => <Input {...p} value={form.agreed_price} onChange={set('agreed_price')} inputMode="numeric" required />}
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setJobStep(2)}>Back</Button>
            <Button type="button" onClick={() => setJobStep(4)} disabled={!form.agreed_price}>Next</Button>
          </div>
        </div>
      )}

      {jobStep === 4 && (
        <form className="grid gap-4" onSubmit={submit}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Front description" optional>
              {(p) => <Input {...p} value={form.front_description} onChange={set('front_description')} />}
            </Field>
            <Field label="Back description" optional>
              {(p) => <Input {...p} value={form.back_description} onChange={set('back_description')} />}
            </Field>
          </div>
          <details className="rounded-[var(--radius-control)] border border-line bg-paper p-3">
            <summary className="min-h-11 cursor-pointer content-center text-[15px] font-bold">More options: deposit, discount and payment method</summary>
            <div className="mt-3 grid gap-4">
              <Field label="Deposit received (KES)" optional>
                {(p) => <Input {...p} value={form.deposit} onChange={set('deposit')} inputMode="numeric" />}
              </Field>
              {canDiscount ? (
                <Field label="Discount (KES)" optional hint="Owner only.">
                  {(p) => <Input {...p} value={form.discount} onChange={set('discount')} inputMode="numeric" />}
                </Field>
              ) : null}
              <div className="grid gap-1.5">
                <span className="text-[15px] font-bold">Deposit paid by</span>
                <Choice label="Deposit paid by" value={form.payment_method} onChange={(v) => setForm({ ...form, payment_method: v })} options={[{ value: 'cash', label: 'Cash' }, { value: 'mpesa', label: 'M-Pesa' }, { value: 'bank', label: 'Bank' }]} />
              </div>
              <Check label="Deposit is required for this job" checked={form.deposit_required} onChange={(v) => setForm({ ...form, deposit_required: v })} />
            </div>
          </details>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setJobStep(3)}>Back</Button>
            <ButtonLink to="/branding" variant="secondary">Cancel</ButtonLink>
            <Button type="submit" loading={busy} disabled={!form.customer || !form.item_description || !form.agreed_price}>Save branding job</Button>
          </div>
        </form>
      )}
    </>
  )
}
