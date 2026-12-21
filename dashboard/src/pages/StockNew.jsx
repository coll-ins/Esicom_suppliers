import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { emptyProduct, productBody, productErrors } from '../components/StockForms'
import { BackLink, Button, Card, Check, ErrorBox, Field, Input, Notice, PageHeader } from '../components/ui'
import { post } from '../lib/api'
import { photoDataUrl } from '../lib/photo'
import { useAuth } from '../lib/auth'
import { kes } from '../lib/money'

const STEPS = ['Product', 'Price', 'Stock', 'Review']
const STEP_ERRORS = [
  ['name', 'unit'],
  ['price', 'pack_size', 'pack_label'],
  ['cost_price', 'reorder_level', 'opening_qty'],
]

const unitBtn = (on) =>
  `min-h-9 rounded-[var(--radius-control)] border px-3 text-sm font-bold ${on ? 'border-navy bg-navy text-white' : 'border-navy/25 bg-white text-navy hover:border-navy hover:bg-paper'}`

export default function StockNew() {
  const navigate = useNavigate()
  const { me } = useAuth()
  const owner = me.role === 'owner'
  const [f, setF] = useState(emptyProduct)
  const [wizard, setWizard] = useState(0)
  const [errors, setErrors] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [photo, setPhoto] = useState('')
  const [photoBusy, setPhotoBusy] = useState(false)
  const [photoError, setPhotoError] = useState(null)
  const photoInput = useRef(null)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const pickPhoto = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setPhotoBusy(true)
    setPhotoError(null)
    try {
      setPhoto(await photoDataUrl(file))
    } catch (ex) {
      setPhotoError(ex)
    } finally {
      setPhotoBusy(false)
    }
  }

  const next = () => {
    const all = productErrors(f, true)
    const e = Object.fromEntries(STEP_ERRORS[wizard].filter((k) => all[k]).map((k) => [k, all[k]]))
    setErrors(e)
    if (Object.keys(e).length) return
    setWizard(wizard + 1)
    window.scrollTo(0, 0)
  }

  const back = () => {
    setErrors({})
    setWizard(wizard - 1)
    window.scrollTo(0, 0)
  }

  const save = async () => {
    const e = productErrors(f, true)
    setErrors(e)
    if (Object.keys(e).length) {
      const step = STEP_ERRORS.findIndex((keys) => keys.some((k) => e[k]))
      if (step >= 0) setWizard(step)
      return
    }
    setBusy(true)
    setError(null)
    try {
      const p = await post('/products/', productBody(f, { owner, canVat: me.can_set_vat_exempt, isNew: true }))
      if (photo) {
        try {
          await post(`/products/${p.id}/photo/`, { photo })
        } catch {
          // The product is saved. The photo can be added again on the product page.
        }
      }
      navigate(`/stock/${p.id}`)
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const progress = (
    <div className="mb-6 flex items-center gap-2" aria-label="Progress">
      {STEPS.map((s, i) => (
        <div key={s} className="flex items-center gap-2">
          <span className={`grid size-8 place-items-center rounded-full text-[13px] font-bold ${i === wizard ? 'bg-navy text-white' : i < wizard ? 'bg-blue text-white' : 'bg-paper text-muted border border-line'}`}>{i + 1}</span>
          <span className={`hidden text-[13px] font-bold sm:inline ${i === wizard ? 'text-navy' : 'text-muted'}`}>{s}</span>
          {i < STEPS.length - 1 ? <span className="mx-1 h-px w-6 bg-line sm:w-10" /> : null}
        </div>
      ))}
    </div>
  )

  const nav = (
    <div className="mt-6 mb-24 flex flex-wrap items-center justify-between gap-3 lg:mb-0">
      {wizard > 0 ? <Button variant="secondary" onClick={back}>Back</Button> : <BackLink to="/stock" label="stock" />}
      {wizard < STEPS.length - 1 ? (
        <Button onClick={next}>Next</Button>
      ) : (
        <Button onClick={save} loading={busy}>Save product</Button>
      )}
    </div>
  )

  const packLabel = (f.pack_label || '').trim()

  return (
    <>
      <PageHeader title="Add product">
        Add one product at a time. Answer the questions page by page, then save.
      </PageHeader>
      <ErrorBox error={error} />
      {progress}

      {wizard === 0 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">1. Product</h2>
          <Field label="Name" hint="As customers know it. Example: A4 printing paper, 80gsm." error={errors.name}>
            {(p) => <Input {...p} value={f.name} maxLength={160} autoComplete="off" onChange={set('name')} />}
          </Field>
          <div className="grid gap-1.5">
            <span className="text-[15px] font-bold">Sold by <span className="font-normal text-muted">(unit a customer buys)</span></span>
            <div className="flex flex-wrap gap-2">
              {['piece', 'ream', 'kg', 'litre', 'metre', 'box', 'pack'].map((u) => (
                <button key={u} type="button" onClick={() => setF({ ...f, unit: u })} className={unitBtn(f.unit === u)}>{u}</button>
              ))}
            </div>
            {errors.unit ? <span className="text-sm text-danger">{errors.unit}</span> : null}
          </div>
          <div className="grid gap-2 justify-self-start">
            <span className="text-[15px] font-bold">Photo <span className="font-normal text-muted">(optional, shows when you pick items in a sale)</span></span>
            <ErrorBox error={photoError} />
            <input ref={photoInput} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={pickPhoto} />
            {photo ? (
              <div className="grid gap-2">
                <img src={photo} alt="Product photo preview" className="aspect-[4/3] w-[200px] rounded-[var(--radius-control)] border-2 border-line object-cover" />
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" loading={photoBusy} onClick={() => photoInput.current?.click()}>Change photo</Button>
                  <Button variant="danger" disabled={photoBusy} onClick={() => setPhoto('')}>Remove</Button>
                </div>
              </div>
            ) : (
              <Button variant="secondary" loading={photoBusy} onClick={() => photoInput.current?.click()}>Add photo</Button>
            )}
          </div>
        </Card>
      )}

      {wizard === 1 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">2. Price</h2>
          <Field label="Selling price (KES)" hint="Per unit, before VAT. Example: 650." error={errors.price}>
            {(p) => <Input {...p} inputMode="numeric" value={f.price} onChange={set('price')} />}
          </Field>
          <div className="grid gap-2">
            <button type="button" onClick={() => setF({ ...f, pack_label: f.pack_label ? '' : 'box', pack_size: f.pack_label ? '1' : '6' })} className={`min-h-10 justify-self-start rounded-[var(--radius-control)] border px-3 text-sm font-bold ${f.pack_label ? 'border-navy bg-navy text-white' : 'border-navy/25 bg-white text-navy hover:border-navy hover:bg-paper'}`}>
              {f.pack_label ? 'Sold as pack: on' : 'Also sell as pack'}
            </button>
            {f.pack_label ? (
              <div className="grid gap-3">
                <div className="grid gap-1.5">
                  <span className="text-[15px] font-bold">Units per pack</span>
                  <div className="flex flex-wrap gap-2">
                    {[6, 12, 24, 50, 100].map((n) => (
                      <button key={n} type="button" onClick={() => setF({ ...f, pack_size: String(n) })} className={unitBtn(String(f.pack_size) === String(n))}>{n}</button>
                    ))}
                    <button type="button" onClick={() => setF({ ...f, pack_size: f.pack_size === 'other' ? '6' : 'other' })} className={unitBtn(f.pack_size === 'other')}>Other</button>
                  </div>
                </div>
                {f.pack_size === 'other' ? (
                  <Field label="Pack size" hint="How many units per pack. Example: 30." error={errors.pack_size}>
                    {(p) => <Input {...p} inputMode="numeric" value={f.pack_size === 'other' ? '' : f.pack_size} onChange={(e) => setF({ ...f, pack_size: e.target.value || 'other' })} />}
                  </Field>
                ) : null}
                <Field label="Pack name" hint="Example: box, carton." error={errors.pack_label}>
                  {(p) => <Input {...p} value={f.pack_label} maxLength={30} onChange={set('pack_label')} />}
                </Field>
                {errors.pack_size && f.pack_size !== 'other' ? <span className="text-sm text-danger">{errors.pack_size}</span> : null}
                {f.price && f.pack_size && f.pack_size !== 'other' ? (
                  <Notice tone="info">Pack price: {kes(Number(f.price) * Number(f.pack_size))} (piece price {kes(Number(f.price))} x {f.pack_size}).</Notice>
                ) : null}
              </div>
            ) : null}
          </div>
        </Card>
      )}

      {wizard === 2 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">3. Stock and extras</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Starting stock" hint="Count on the shelf today, in units. Example: 20." error={errors.opening_qty}>
              {(p) => <Input {...p} inputMode="numeric" value={f.opening_qty} onChange={set('opening_qty')} />}
            </Field>
            <Field label="Reorder level" hint="Goes on the buy list at or below this. Example: 5." error={errors.reorder_level}>
              {(p) => <Input {...p} inputMode="numeric" value={f.reorder_level} onChange={set('reorder_level')} />}
            </Field>
          </div>
          {owner ? (
            <Field label="Cost price (KES)" optional hint="What you pay per unit, before VAT. Only you see it. Used for profit." error={errors.cost_price}>
              {(p) => <Input {...p} inputMode="numeric" value={f.cost_price ?? ''} onChange={set('cost_price')} />}
            </Field>
          ) : null}
          {me.can_set_vat_exempt ? (
            <Check label="VAT exempt" hint="Tick only for items with no VAT, for example exercise books." checked={f.vat_exempt} onChange={(v) => setF({ ...f, vat_exempt: v })} />
          ) : <p className="m-0 text-sm text-muted">VAT: {f.vat_exempt ? 'exempt' : 'charged'}. Only the owner can change this.</p>}
        </Card>
      )}

      {wizard === 3 && (
        <Card className="grid gap-4">
          <h2 className="text-[18px]">4. Review</h2>
          <dl className="grid gap-2 text-[15px]">
            <div className="flex justify-between gap-3"><dt className="text-muted">Name</dt><dd className="m-0 font-bold text-right">{f.name.trim()}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Sold by</dt><dd className="m-0 font-bold">{f.unit}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Selling price</dt><dd className="m-0 font-bold tnum">{kes(Number(f.price) || 0)}</dd></div>
            {packLabel ? (
              <div className="flex justify-between gap-3"><dt className="text-muted">Pack</dt><dd className="m-0 font-bold">1 {packLabel} = {f.pack_size} {f.unit}</dd></div>
            ) : null}
            <div className="flex justify-between gap-3"><dt className="text-muted">Starting stock</dt><dd className="m-0 font-bold tnum">{f.opening_qty} {f.unit}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Reorder level</dt><dd className="m-0 font-bold tnum">{f.reorder_level}</dd></div>
            {owner && f.cost_price !== '' ? (
              <div className="flex justify-between gap-3"><dt className="text-muted">Cost price</dt><dd className="m-0 font-bold tnum">{kes(Number(f.cost_price) || 0)}</dd></div>
            ) : null}
            <div className="flex justify-between gap-3"><dt className="text-muted">VAT</dt><dd className="m-0 font-bold">{f.vat_exempt ? 'Exempt' : 'Charged'}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-muted">Photo</dt><dd className="m-0 font-bold">{photo ? 'Added' : 'None'}</dd></div>
          </dl>
          {photo ? <img src={photo} alt="Product photo preview" className="aspect-[4/3] w-[200px] rounded-[var(--radius-control)] border-2 border-line object-cover" /> : null}
          <Notice tone="info">Save this product? Stock starts at {f.opening_qty} {f.unit}.</Notice>
        </Card>
      )}

      {nav}
    </>
  )
}
