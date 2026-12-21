import { useState } from 'react'
import { Button, ButtonLink, Card, Choice, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Pill, Select, TextArea, dateText, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { can } from '../lib/permissions'
import { kes } from '../lib/money'

function Action({ label, path, body, onDone, variant = 'primary' }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      await post(path, body ?? {})
      onDone()
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="grid gap-2">
      <div><Button variant={variant} loading={busy} onClick={run}>{label}</Button></div>
      <ErrorBox error={error} />
    </div>
  )
}

function VersionForm({ job, onDone }) {
  const [front, setFront] = useState('')
  const [back, setBack] = useState('')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/branding-jobs/${job.id}/designs/`, { front_description: front, back_description: back, design_text: text })
      setFront(''); setBack(''); setText('')
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="grid gap-3" onSubmit={submit}>
      <ErrorBox error={error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Front description">
          {(p) => <Input {...p} value={front} onChange={(e) => setFront(e.target.value)} maxLength={500} required />}
        </Field>
        <Field label="Back description">
          {(p) => <Input {...p} value={back} onChange={(e) => setBack(e.target.value)} maxLength={500} required />}
        </Field>
      </div>
      <Field label="Design text" hint="At least a logo file or design text is needed. Put the logo wording or instructions here.">
        {(p) => <Input {...p} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />}
      </Field>
      <div><Button type="submit" variant="secondary" loading={busy}>Submit design version</Button></div>
    </form>
  )
}

function PriceForm({ job, onDone }) {
  const [price, setPrice] = useState(String(job.agreed_price))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/branding-jobs/${job.id}/price/`, { agreed_price: Number(price) })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="flex flex-wrap items-end gap-2" onSubmit={submit}>
      <div className="w-44">
        <Field label="Agreed price (KES)">
          {(p) => <Input {...p} value={price} onChange={(e) => setPrice(e.target.value.replace(/[^0-9]/g, ''))} inputMode="numeric" />}
        </Field>
      </div>
      <Button type="submit" variant="secondary" loading={busy}>Update price</Button>
      {error ? <div className="w-full"><ErrorBox error={error} /></div> : null}
    </form>
  )
}

function CostForm({ job, showCosts, onDone }) {
  const [kind, setKind] = useState('printer_charge')
  const [amount, setAmount] = useState('')
  const [reference, setReference] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/branding-jobs/${job.id}/costs/`, { kind, amount: Number(amount), reference })
      setAmount(''); setReference('')
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="grid gap-3" onSubmit={submit}>
      {showCosts ? (
        <div>
          <div className="font-bold">Costs</div>
          {(job.costs || []).length ? (
            <ul className="m-0 mt-1 grid list-none gap-1 p-0 text-sm">
              {(job.costs || []).map((c) => (
                <li key={c.id}>{c.kind === 'printer_charge' ? 'Printer charge' : 'Plain items'}: {kes(c.amount)}{c.reference ? ` (${c.reference})` : ''}</li>
              ))}
            </ul>
          ) : <p className="m-0 mt-1 text-sm text-muted">No costs recorded yet.</p>}
        </div>
      ) : null}
      <ErrorBox error={error} />
      <div className="grid gap-2">
        <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Cost type</span>
        <Choice label="Cost type" value={kind} onChange={setKind} options={[{ value: 'printer_charge', label: 'Printer charge' }, { value: 'plain_items', label: 'Plain items' }]} />
      </div>
      <div className="grid gap-3 sm:grid-cols-[140px_minmax(0,1fr)_auto] sm:items-end">
        <Field label="Amount (KES)">
          {(p) => <Input {...p} value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^0-9]/g, ''))} inputMode="numeric" required />}
        </Field>
        <Field label="Reference" optional>
          {(p) => <Input {...p} value={reference} onChange={(e) => setReference(e.target.value)} maxLength={100} />}
        </Field>
        <Button type="submit" variant="secondary" loading={busy} disabled={!amount}>Add cost</Button>
      </div>
    </form>
  )
}

function MeetingForm({ job, onDone }) {
  const [attendees, setAttendees] = useState('')
  const [agreed, setAgreed] = useState('')
  const [visibility, setVisibility] = useState('internal')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/branding-jobs/${job.id}/meetings/`, { attendees, agreed, visibility })
      setAttendees(''); setAgreed('')
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="grid gap-3" onSubmit={submit}>
      <ErrorBox error={error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Attendees">
          {(p) => <Input {...p} value={attendees} onChange={(e) => setAttendees(e.target.value)} maxLength={300} required />}
        </Field>
        <div className="grid gap-1.5">
          <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Visible to customer?</span>
          <Choice label="Visible to customer?" value={visibility} onChange={setVisibility} options={[{ value: 'internal', label: 'Internal note' }, { value: 'customer', label: 'Customer can see' }]} />
        </div>
      </div>
      <Field label="Agreed" optional>
        {(p) => <TextArea {...p} value={agreed} onChange={(e) => setAgreed(e.target.value)} />}
      </Field>
      <div><Button type="submit" variant="secondary" loading={busy}>Record meeting</Button></div>
    </form>
  )
}

function ProductionForm({ job, products, onDone }) {
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const available = (products || []).filter((p) => p.active !== false)

  const updateRow = (index, key, value) => {
    setRows(rows.map((row, i) => (i === index ? { ...row, [key]: value } : row)))
  }
  const addRow = () => setRows([...rows, { product_id: '', qty: '' }])
  const removeRow = (index) => setRows(rows.filter((_, i) => i !== index))

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    const items = []
    for (const row of rows) {
      if (!row.product_id && !row.qty) continue
      if (!row.product_id) {
        setError('Choose a product for each plain item row.')
        return
      }
      const product = available.find((p) => String(p.id) === String(row.product_id))
      const qty = Number(row.qty)
      if (!Number.isInteger(qty) || qty <= 0) {
        setError('Enter a whole quantity for each plain item.')
        return
      }
      if (product && qty > product.on_hand) {
        setError(`Only ${product.on_hand} ${product.unit} of ${product.name} left in stock.`)
        return
      }
      items.push({ product_id: product.id, qty })
    }
    setBusy(true)
    try {
      await post(`/branding-jobs/${job.id}/production/`, { items })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="grid gap-3" onSubmit={submit}>
      <ErrorBox error={error} />
      <p className="m-0 text-sm text-muted">Add plain stock items used for this job. They leave stock FIFO and move to WIP. Leave this empty if the job uses no plain stock.</p>
      {rows.map((row, index) => (
        <div key={index} className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_120px_auto] sm:items-end">
          <Field label="Plain item">
            {(p) => (
              <Select {...p} value={row.product_id} onChange={(e) => updateRow(index, 'product_id', e.target.value)} required>
                <option value="">Choose a product</option>
                {available.map((prod) => (
                  <option key={prod.id} value={prod.id}>{prod.name} ({prod.on_hand} {prod.unit} on hand)</option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Quantity">
            {(p) => (
              <Input
                {...p}
                inputMode="numeric"
                value={row.qty}
                onChange={(e) => updateRow(index, 'qty', e.target.value.replace(/[^0-9]/g, ''))}
                required
              />
            )}
          </Field>
          <Button type="button" variant="secondary" onClick={() => removeRow(index)}>Remove</Button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" onClick={addRow} disabled={!available.length}>Add plain item</Button>
        <Button type="submit" loading={busy}>Start production</Button>
      </div>
      {!available.length ? <p className="m-0 text-sm text-muted">No active products are available. You can still start production with no plain items.</p> : null}
    </form>
  )
}

function CancelForm({ job, onDone }) {
  const [reason, setReason] = useState('')
  const [charged, setCharged] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await post(`/branding-jobs/${job.id}/cancel/`, { reason, amount_charged: Number(charged || 0) })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="grid gap-3" onSubmit={submit}>
      <ErrorBox error={error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Cancellation reason" hint="Example: Customer changed their mind.">
          {(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} required />}
        </Field>
        <Field label="Amount charged (KES)" optional hint="What the owner agrees to keep, for example a printer charge already paid.">
          {(p) => <Input {...p} value={charged} onChange={(e) => setCharged(e.target.value.replace(/[^0-9]/g, ''))} inputMode="numeric" />}
        </Field>
      </div>
      <div><Button type="submit" variant="danger" loading={busy} disabled={!reason}>Cancel job</Button></div>
    </form>
  )
}

function JobCard({ job, customer, products, showCosts, onChanged }) {
  const closed = ['delivered', 'cancelled'].includes(job.internal_status)
  const approved = !!job.approved_design_version
  return (
    <Card className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-[18px]">{job.number}: {job.item_description}</h3>
          <div className="text-sm text-muted">
            {customer ? customer.name : `Customer #${job.customer}`}. Agreed price {kes(job.agreed_price - job.discount)}
            {job.deposit > 0 ? `, deposit held ${kes(job.deposit)}` : ''}. {job.locked_at ? `Price locked ${dateText(job.locked_at)}.` : 'Price not locked.'}
          </div>
        </div>
        <Pill status={job.internal_status} />
      </div>

      <div className="grid gap-2">
        <div className="font-bold">Design versions</div>
        {job.design_versions.length ? (
          <ul className="m-0 grid list-none gap-2 p-0">
            {job.design_versions.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-control)] border border-line px-3 py-2">
                <span>
                  <b>Version {v.version_number}</b> <Pill status={v.status} />
                  <span className="block text-sm text-muted">Front: {v.front_description}. Back: {v.back_description}.{v.design_text ? ` Text: ${v.design_text}` : ''}</span>
                </span>
                {!approved && v.status !== 'approved' ? (
                  <Action label="Approve this version" path={`/design-versions/${v.id}/approve/`} onDone={onChanged} />
                ) : null}
              </li>
            ))}
          </ul>
        ) : <p className="m-0 text-sm text-muted">No design version yet.</p>}
      </div>

      {!closed && !approved ? (
        <div className="grid gap-4 rounded-[var(--radius-control)] border border-line bg-paper p-4">
          <div className="font-bold">Add a design version</div>
          <VersionForm job={job} onDone={onChanged} />
          <PriceForm job={job} onDone={onChanged} />
        </div>
      ) : null}

      {!closed ? (
        <div className="grid gap-4 rounded-[var(--radius-control)] border border-line bg-paper p-4">
          <div className="font-bold">Production and costs</div>
          {showCosts ? <CostForm job={job} showCosts={showCosts} onDone={onChanged} /> : null}
          {approved && job.internal_status === 'approved' ? (
            <ProductionForm job={job} products={products} onDone={onChanged} />
          ) : null}
          {job.internal_status === 'in_production' ? (
            <div className="flex flex-wrap gap-2">
              <Action label="Mark delivered" path={`/branding-jobs/${job.id}/deliver/`} onDone={onChanged} />
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="grid gap-3 rounded-[var(--radius-control)] border border-line bg-paper p-4">
        <div className="font-bold">Meetings</div>
        {job.meetings.length ? (
          <ul className="m-0 grid list-none gap-1 p-0 text-sm">
            {job.meetings.map((m) => (
              <li key={m.id}>{dateText(m.meeting_time)}: {m.attendees}. {m.agreed}{m.visibility === 'customer' ? ' (customer can see)' : ' (internal)'}</li>
            ))}
          </ul>
        ) : <p className="m-0 text-sm text-muted">No meetings recorded yet.</p>}
        {!closed ? <MeetingForm job={job} onDone={onChanged} /> : null}
      </div>

      {!closed ? (
        <div className="grid gap-2 rounded-[var(--radius-control)] border border-danger/30 bg-danger-bg/40 p-4">
          <div className="font-bold text-danger">Cancel this job</div>
          <CancelForm job={job} onDone={onChanged} />
        </div>
      ) : null}
    </Card>
  )
}

export default function Branding() {
  const { me } = useAuth()
  const [list, error, reload] = useLoad(() => get('/branding-jobs/'))
  const [customers, custError] = useLoad(() => get('/customers/'))
  const [products, prodError] = useLoad(() => get('/products/'))
  // (new-job creation moved to /branding/new)
  const showCosts = can(me, 'cost.view')

  return (
    <>
      <PageHeader
        title="Branding jobs"
        actions={<ButtonLink to="/branding/new" variant="primary">New branding job</ButtonLink>}
      >
        Design versions, approvals, meetings, costs, production and delivery for branded items.
      </PageHeader>
      <ErrorBox error={error || custError || prodError} onRetry={error ? reload : undefined} />
      {!list && !error ? <Loading /> : null}
      {list && !list.length ? <Empty title="No branding jobs yet">Create one when a customer asks for printed or branded items.</Empty> : null}
      <div className="grid gap-4">
        {(list || []).map((job) => (
          <JobCard
            key={job.id}
            job={job}
            customer={(customers || []).find((c) => c.id === job.customer)}
            products={products || []}
            showCosts={showCosts}
            onChanged={reload}
          />
        ))}
      </div>


    </>
  )
}
