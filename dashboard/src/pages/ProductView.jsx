import { useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { MoveDialog, ProductFields, QuickSaleDialog, productBody, productErrors } from '../components/StockForms'
import { BackLink, Button, Card, ErrorBox, Loading, Notice, PageHeader, Pill, Table, dateText, useLoad } from '../components/ui'
import { api, get, patch, post, productPhotoUrl } from '../lib/api'
import { photoDataUrl } from '../lib/photo'
import { useAuth } from '../lib/auth'
import { kes } from '../lib/money'

export default function ProductView() {
  const { id } = useParams()
  const { me } = useAuth()
  const owner = me.role === 'owner'
  const [p, error, reload] = useLoad(() => get(`/products/${id}/`), [id])
  const [f, setF] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(false)
  const [move, setMove] = useState(null)
  const [selling, setSelling] = useState(false)
  const [notice, setNotice] = useState('')

  if (error) return <><BackLink to="/stock" label="stock" /><ErrorBox error={error} onRetry={reload} /></>
  if (!p) return <Loading />
  const form = f || { ...p, price: String(p.price), reorder_level: String(p.reorder_level), cost_price: p.cost_price ?? '' }

  const save = async () => {
    const e = productErrors(form, false)
    setErrors(e)
    if (Object.keys(e).length) return
    setBusy(true)
    setSaveError(null)
    try {
      await patch(`/products/${p.id}/`, productBody(form, { owner, canVat: me.can_set_vat_exempt, isNew: false }))
      setF(null)
      setSaved(true)
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async () => {
    if (p.active && !window.confirm(`Hide ${p.name}? It disappears from sales and lists. You can restore it later.`)) return
    await patch(`/products/${p.id}/`, { active: !p.active })
    reload()
  }

  return (
    <>
      <PageHeader
        back={<BackLink to="/stock" label="stock" />}
        title={p.name}
        actions={<>
          <Button disabled={p.on_hand <= 0} onClick={() => { setNotice(''); setSelling(true) }}>Sold</Button>
          <Button variant="secondary" onClick={() => setMove('receive')}>Receive</Button>
          <Button variant="secondary" disabled={p.on_hand <= 0} onClick={() => setMove('take_out')}>Take out</Button>
        </>}
      >
        <span className="inline-flex items-center gap-2">
          <b className="tnum text-navy">{p.on_hand} {p.unit}{p.on_hand === 1 ? '' : 's'} on hand</b> <Pill status={p.status} />
          {p.pack_size > 1 ? <span className="text-sm text-muted">1 {p.pack_label} = {p.pack_size} {p.unit}</span> : null}
        </span>
      </PageHeader>
      {!p.active ? <Notice tone="warn">This product is hidden from sales and lists.</Notice> : null}
      {notice ? <Notice>{notice}</Notice> : null}
      <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <div className="grid gap-3">
          <h2 className="text-[18px]">Stock history</h2>
          <Table head={['When', 'What', { label: 'Qty', right: true }, 'By', ...(owner ? [{ label: 'Cost', right: true }] : [])]}>
            {p.movements.map((m) => (
              <tr key={m.id}>
                <td className="whitespace-nowrap">{dateText(m.at)}</td>
                <td>{m.kind_label}{m.note ? <span className="block text-sm text-muted">{m.note}</span> : null}</td>
                <td className={`text-right font-bold tnum ${m.qty < 0 ? 'text-danger' : 'text-ok'}`}>{m.qty > 0 ? `+${m.qty}` : m.qty}</td>
                <td className="text-sm text-muted">{m.by}</td>
                {owner ? <td className="text-right tnum">{m.unit_cost !== null && m.unit_cost !== undefined ? kes(m.unit_cost) : ''}</td> : null}
              </tr>
            ))}
          </Table>
        </div>
        <Card className="grid gap-4">
          <h2 className="text-[18px]">Details</h2>
          {saved ? <Notice>Saved.</Notice> : null}
          <ErrorBox error={saveError} />
          <ProductPhoto product={p} onChanged={reload} />
          <ProductFields f={form} setF={(v) => { setF(v); setSaved(false) }} errors={errors} />
          <Button loading={busy} onClick={save}>Save changes</Button>
          <Button variant={p.active ? 'danger' : 'secondary'} onClick={toggleActive}>{p.active ? 'Hide product' : 'Restore product'}</Button>
        </Card>
      </div>
      {move ? (
        <MoveDialog
          product={p}
          kind={move}
          onClose={() => setMove(null)}
          onDone={(r) => {
            setMove(null)
            setNotice(r?.status === 'pending' ? 'Stock event sent for owner approval.' : r?.status === 'posted' ? 'Stock event posted.' : '')
            reload()
          }}
        />
      ) : null}
      {selling ? (
        <QuickSaleDialog
          product={p}
          onClose={() => setSelling(false)}
          onDone={(r) => {
            const line = r.invoice?.lines?.[0]
            const qty = line?.qty ?? 1
            let msg = `Sold ${qty} x ${p.name} for ${kes(r.invoice?.total ?? 0)}.`
            if (owner && p.cost_price != null && line) msg += ` Profit ${kes(line.amount - p.cost_price * qty)}.`
            setSelling(false)
            setNotice(msg)
            reload()
          }}
        />
      ) : null}
    </>
  )
}

// Product photo: shown on the sale screen. The browser shrinks the photo before upload.
function ProductPhoto({ product, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const input = useRef(null)
  const url = productPhotoUrl(product)

  const pick = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setBusy(true)
    setErr(null)
    try {
      const photo = await photoDataUrl(file)
      await post(`/products/${product.id}/photo/`, { photo })
      onChanged()
    } catch (ex) {
      setErr(ex)
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!window.confirm(`Remove the photo of ${product.name}?`)) return
    setBusy(true)
    setErr(null)
    try {
      await api(`/products/${product.id}/photo/`, { method: 'DELETE' })
      onChanged()
    } catch (ex) {
      setErr(ex)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-2">
      <span className="text-[12px] font-bold uppercase tracking-[0.08em]">Photo</span>
      <div className="aspect-[4/3] overflow-hidden rounded-[var(--radius-control)] border-2 border-line bg-paper">
        {url ? (
          <img src={url} alt={product.name} className="size-full object-cover" />
        ) : (
          <div className="grid size-full place-items-center px-3 text-center text-sm text-muted">No photo yet. It shows on the sale screen under the items.</div>
        )}
      </div>
      <ErrorBox error={err} />
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={pick} />
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" loading={busy} onClick={() => input.current?.click()}>{url ? 'Change photo' : 'Add photo'}</Button>
        {url ? <Button variant="danger" disabled={busy} onClick={remove}>Remove</Button> : null}
      </div>
    </div>
  )
}
