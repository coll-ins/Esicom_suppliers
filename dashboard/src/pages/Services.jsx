import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, useLoad } from '../components/ui'
import { get, post } from '../lib/api'
import { kes } from '../lib/money'

export default function Services() {
  const [list, error, reload] = useLoad(() => get('/services/'))
  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState({ name: '', unit: 'job', price: '' })
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setSaveError(null)
    setSaved(null)
    try {
      await post('/services/', { name: form.name, unit: form.unit, price: Number(form.price || 0) })
      setSaved('Service saved.')
      setForm({ name: '', unit: 'job', price: '' })
      setAdding(false)
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="Services" actions={<Button onClick={() => setAdding(true)}>New service</Button>}>
        Printing, scanning and other services you sell. These appear on the Items step when recording a sale or quotation.
      </PageHeader>
      <ErrorBox error={error} onRetry={reload} />
      {!list && !error ? <Loading /> : null}
      {list && !list.length ? <Empty title="No services yet">Add printing, scanning and other services above.</Empty> : null}
      {list?.length ? (
        <Card className="p-0">
          <ul className="divide-y divide-line">
            {list.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-3 px-5 py-3">
                <span className="min-w-0">
                  <span className="block font-bold">{s.name}</span>
                  <span className="block text-sm text-muted">{s.unit}</span>
                </span>
                <span className="font-bold tnum">{kes(s.price)}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      <div className="mt-6 grid gap-3">
        <Card className="grid gap-2">
          <h2 className="text-[18px]">Branding jobs</h2>
          <p className="m-0 text-sm text-muted">Printed and branded items with design versions, costs and delivery.</p>
          <Link to="/branding" className="font-bold text-blue">Open branding jobs</Link>
        </Card>
      </div>
      {adding ? (
        <Card className="mt-6 grid gap-4">
          <h2 className="text-[18px]">New service</h2>
          <ErrorBox error={saveError} />
          {saved ? <Notice>{saved}</Notice> : null}
          <form className="grid gap-4" onSubmit={submit}>
            <Field label="Name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />}</Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Unit">{(p) => <Input {...p} value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} required />}</Field>
              <Field label="Price (KES)">{(p) => <Input {...p} value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value.replace(/[^0-9]/g, '') })} inputMode="numeric" required />}</Field>
            </div>
            <div className="flex gap-2">
              <Button type="submit" loading={busy} disabled={!form.name || !form.price}>Save service</Button>
              <Button variant="secondary" type="button" onClick={() => setAdding(false)}>Cancel</Button>
            </div>
          </form>
        </Card>
      ) : null}
    </>
  )
}