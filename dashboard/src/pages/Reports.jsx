import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Band, Bars, Button, ButtonLink, Card, Choice, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Stat, Table, TotalsRows, dateText, todayIso, useLoad } from '../components/ui'
import { get, post, reportFileUrl } from '../lib/api'
import { useAuth } from '../lib/auth'
import { kes, num } from '../lib/money'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const METHOD = { mpesa: 'M-Pesa', cash: 'Cash', bank: 'Bank' }

function Money({ range }) {
  const [d, error, reload] = useLoad(() => get(`/reports/money/?from=${range.from}&to=${range.to}`), [range.from, range.to])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
      <Card className="grid gap-3">
        <h2 className="text-[18px]">Money in by day</h2>
        {d.by_day.length ? (
          <Bars
            labelWidth="w-20"
            formatValue={kes}
            rows={d.by_day.map((r) => ({
              label: new Date(r.day + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }),
              value: r.in,
            }))}
          />
        ) : <p className="m-0 text-muted">No money received in these dates.</p>}
      </Card>
      <Card className="grid gap-3">
        <TotalsRows rows={[
          ...Object.entries(d.by_method).map(([m, v]) => [METHOD[m] || m, v]),
          ['Refunds paid out', d.refunds_out],
          ['Voided payments', d.voided_payments],
          d.stock_bought !== undefined && ['Stock bought (cost)', d.stock_bought],
        ]} />
        <Band label="Money net of refunds and voids" amount={d.money_net} />
      </Card>
    </div>
  )
}

function Aging() {
  const [d, error, reload] = useLoad(() => get('/reports/aging/'))
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />
  const cols = ['0-30', '31-60', '61-90', '90+']
  return (
    <div className="grid gap-4">
      <p className="m-0 text-muted">Unpaid invoices by days since they were issued.</p>
      <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
        {cols.map((c) => (
          <Stat
            key={c}
            label={`${c} days`}
            value={kes(d.buckets[c])}
            sub={d.buckets[c] ? 'Unpaid invoices' : 'Nothing unpaid'}
            tone={c === '90+' && d.buckets[c] ? 'danger' : undefined}
          />
        ))}
      </div>
      {d.customers.length ? (
        <Table head={['Customer', ...cols.map((c) => ({ label: c, right: true })), { label: 'Total', right: true }]}>
          {d.customers.map((r) => (
            <tr key={r.id}>
              <td><Link to={`/customers/${r.id}`} className="font-bold text-navy underline">{r.customer}</Link></td>
              {cols.map((c) => <td key={c} className="text-right tnum">{r[c] ? num(r[c]) : ''}</td>)}
              <td className="text-right font-bold tnum">{num(r.total)}</td>
            </tr>
          ))}
        </Table>
      ) : <Empty title="Nobody owes anything" />}
    </div>
  )
}

function Sales({ range }) {
  const [d, error, reload] = useLoad(() => get(`/reports/sales/?from=${range.from}&to=${range.to}`), [range.from, range.to])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />
  return (
    <div className="grid gap-6">
      <Card className="grid gap-3">
        <TotalsRows rows={[
          ['Gross invoices', d.gross_invoiced],
          ['Credit notes', d.credits_issued],
          ['Voided invoices', d.voided_invoices],
          ['Voided credit notes', d.voided_credit_notes],
        ]} />
        <Band label="Net invoiced activity (incl. VAT)" amount={d.total} />
        <p className="m-0 text-sm text-muted">{d.note}</p>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="grid gap-2">
          <h2 className="text-[18px]">By customer</h2>
          <Table head={['Customer', { label: 'Invoices', right: true }, { label: 'Credits', right: true }, { label: 'Net total', right: true }]}>
            {d.by_customer.map((r) => (
              <tr key={r.id}><td><Link to={`/customers/${r.id}`} className="text-navy underline">{r.name}</Link></td><td className="text-right tnum">{num(r.invoice_count)}</td><td className="text-right tnum">{num(r.credit_note_count)}</td><td className="text-right font-bold tnum">{num(r.total)}</td></tr>
            ))}
          </Table>
        </div>
        <div className="grid gap-2">
          <h2 className="text-[18px]">By product (before VAT)</h2>
          <Table head={['Product', { label: 'Qty', right: true }, { label: 'Sales', right: true }]}>
            {d.by_product.map((r) => (
              <tr key={r.name}><td>{r.name}</td><td className="text-right tnum">{num(r.qty)}</td><td className="text-right font-bold tnum">{num(r.sales)}</td></tr>
            ))}
          </Table>
        </div>
      </div>
    </div>
  )
}

function Profit({ range }) {
  const [d, error, reload] = useLoad(() => get(`/reports/profit/?from=${range.from}&to=${range.to}`), [range.from, range.to])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />
  return (
    <div className="grid gap-6">
      <Card className="grid gap-3">
        <h2 className="text-[18px]">Sales, cost and profit</h2>
        <Bars
          labelWidth="w-16"
          formatValue={kes}
          rows={[
            { label: 'Sales', value: d.sales_ex_vat, color: 'var(--color-blue)' },
            { label: 'Cost', value: d.cost, color: 'var(--color-muted)' },
            { label: 'Profit', value: Math.abs(d.profit), color: d.profit < 0 ? 'var(--color-danger)' : 'var(--color-ok)' },
          ]}
        />
        {d.profit < 0 ? <p className="m-0 text-sm text-danger">Profit bar shows a loss of {kes(Math.abs(d.profit))}.</p> : null}
      </Card>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        <Table head={['Item', { label: 'Sales', right: true }, { label: 'Cost', right: true }, { label: 'Profit', right: true }]}>
          {d.items.map((r) => (
            <tr key={r.name}>
              <td>{r.name}{r.cost_unknown ? <span className="block text-sm text-muted">{kes(r.cost_unknown)} sold with no cost price</span> : null}</td>
              <td className="text-right tnum">{num(r.sales)}</td>
              <td className="text-right tnum">{num(r.cost)}</td>
              <td className={`text-right font-bold tnum ${r.profit < 0 ? 'text-danger' : ''}`}>{num(r.profit)}</td>
            </tr>
          ))}
        </Table>
        <Card className="grid gap-3">
          <TotalsRows rows={[['Sales before VAT', d.sales_ex_vat], ['Cost of those items', d.cost], d.sales_without_cost > 0 && ['Sales with no cost price', d.sales_without_cost]]} />
          <Band label="Profit" amount={d.profit} />
          <p className="m-0 text-sm text-muted">{d.note}</p>
        </Card>
      </div>
    </div>
  )
}

function Vat() {
  const [year, setYear] = useState(new Date().getFullYear())
  const [d, error, reload] = useLoad(() => get(`/reports/vat/?year=${year}`), [year])
  return (
    <div className="grid gap-4">
      <div className="max-w-40"><Field label="Year">{(p) => <Input {...p} inputMode="numeric" value={year} onChange={(e) => /^\d{0,4}$/.test(e.target.value) && setYear(e.target.value)} />}</Field></div>
      <ErrorBox error={error} onRetry={reload} />
      {d ? (
        <>
          <Card className="grid gap-3">
            <h2 className="text-[18px]">VAT charged by month</h2>
            <Bars labelWidth="w-10" formatValue={kes} rows={d.months.map((m) => ({ label: MONTHS[m.month - 1], value: m.vat }))} />
          </Card>
          <Table head={['Month', { label: 'Taxable sales', right: true }, { label: 'Exempt sales', right: true }, { label: 'VAT charged', right: true }]}>
            {d.months.map((m) => (
              <tr key={m.month}><td>{MONTHS[m.month - 1]}</td><td className="text-right tnum">{num(m.taxable)}</td><td className="text-right tnum">{num(m.exempt)}</td><td className="text-right font-bold tnum">{num(m.vat)}</td></tr>
            ))}
          </Table>
          <p className="m-0 text-sm text-muted">{d.note} Amounts before VAT. Use this when filing; eTIMS invoices are still issued on the KRA portal.</p>
        </>
      ) : !error ? <Loading /> : null}
    </div>
  )
}

function Archive() {
  const [kind, setKind] = useState('daily')
  const [period, setPeriod] = useState(todayIso())
  const [runs, error, reload] = useLoad(() => get('/reports/'))
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [saved, setSaved] = useState(null)
  const inputType = kind === 'daily' ? 'date' : kind === 'weekly' ? 'date' : 'month'

  const generate = async (correctedOf, originalPeriod) => {
    setBusy(true)
    setSaveError(null)
    setSaved(null)
    try {
      const body = { kind, period: originalPeriod || period }
      if (correctedOf) body.corrected_of = correctedOf
      const run = await post('/reports/generate/', body)
      setSaved(`${run.kind} report for ${run.period} saved to the archive.`)
      reload()
    } catch (err) {
      setSaveError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-4">
      <Card className="grid gap-4">
        <h2 className="text-[18px]">Generate a report</h2>
        <p className="m-0 text-sm text-muted">Daily and weekly reports save under reports/YYYY-MM/week-NN/. Generating a monthly report locks that accounting month.</p>
        <div className="max-w-md"><Choice label="Report kind" value={kind} onChange={setKind} options={[{ value: 'daily', label: 'Daily' }, { value: 'weekly', label: 'Weekly' }, { value: 'monthly', label: 'Monthly' }]} /></div>
        <div className="grid max-w-md items-end gap-3 sm:grid-cols-[1fr_auto]">
          <Field label={kind === 'daily' ? 'Date' : kind === 'weekly' ? 'Any day in the week (Sunday to Saturday)' : 'Month'}>
            {(p) => <Input {...p} type={inputType} value={period} onChange={(e) => setPeriod(e.target.value)} />}
          </Field>
          <Button loading={busy} disabled={!period} onClick={() => generate()}>Generate</Button>
        </div>
        <ErrorBox error={saveError} />
        {saved ? <Notice>{saved}</Notice> : null}
      </Card>

      <ErrorBox error={error} onRetry={reload} />
      {!runs && !error ? <Loading /> : null}
      {runs && !runs.length ? <Empty title="No reports generated yet">Generate a daily, weekly or monthly report above.</Empty> : null}
      {runs?.length ? (
        <Table head={['Kind', 'Period', 'Generated', 'Emailed', 'File', 'Correction of', { label: '', right: true }]}>
          {runs.map((r) => (
            <tr key={r.id}>
              <td className="font-bold capitalize">{r.kind}</td>
              <td>{r.period}</td>
              <td>{dateText(r.generated_at)}</td>
              <td className={r.emailed_at ? '' : 'text-sm text-muted'}>{r.emailed_at ? dateText(r.emailed_at) : 'Not emailed'}</td>
              <td>
                <div className="break-all text-sm text-muted">{r.file_path.split(/[\\/]/).pop()}</div>
                <a href={reportFileUrl(r.id)} download className="mt-1 inline-flex min-h-11 items-center font-bold text-blue underline">Download</a>
              </td>
              <td>{r.corrected_of ? `#${r.corrected_of}` : 'Original'}</td>
              <td className="text-right"><Button variant="quiet" loading={busy} onClick={() => { setKind(r.kind); generate(r.id, r.period) }}>Corrected copy</Button></td>
            </tr>
          ))}
        </Table>
      ) : null}
    </div>
  )
}

function Kra({ range }) {
  const q = `from=${range.from}&to=${range.to}`
  const files = [
    ['Sales and credit notes', 'sales'],
    ['VAT summary', 'vat'],
    ['Purchases', 'purchases'],
  ]
  return (
    <div className="grid gap-4">
      <p className="m-0 text-muted">Manual KRA filing pack built from transaction records. This does not file returns or connect to eTIMS.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {files.map(([label, key]) => (
          <Card key={key} className="grid gap-3">
            <h2 className="text-[17px]">{label}</h2>
            <div className="flex flex-wrap gap-2">
              <ButtonLink href={`/ledger-api/kra/${key}/?${q}&format=csv`} download>Download CSV</ButtonLink>
              <ButtonLink href={`/ledger-api/kra/${key}/?${q}&format=xlsx`} download>Download Excel</ButtonLink>
            </div>
          </Card>
        ))}
      </div>
    </div>
  )
}

export default function Reports() {
  const { me } = useAuth()
  const [tab, setTab] = useState('money')
  const [range, setRange] = useState({ from: todayIso().slice(0, 8) + '01', to: todayIso() })
  const tabs = [
    { value: 'money', label: 'Money' }, { value: 'aging', label: 'Owed' }, { value: 'sales', label: 'Sales' },
    ...(me.role === 'owner' ? [{ value: 'profit', label: 'Profit' }] : []), { value: 'vat', label: 'VAT' },
    { value: 'archive', label: 'Archive' }, { value: 'kra', label: 'KRA exports' },
  ]
  return (
    <>
      <PageHeader title="Reports" />
      <div className="mb-5 grid gap-4">
        <div className="overflow-x-auto"><div className="min-w-[420px] max-w-2xl"><Choice label="Report" value={tab} onChange={setTab} options={tabs} /></div></div>
        {['money', 'sales', 'profit', 'kra'].includes(tab) ? (
          <div className="grid max-w-lg grid-cols-2 gap-4">
            <Field label="From">{(p) => <Input {...p} type="date" value={range.from} onChange={(e) => setRange({ ...range, from: e.target.value })} />}</Field>
            <Field label="To">{(p) => <Input {...p} type="date" value={range.to} onChange={(e) => setRange({ ...range, to: e.target.value })} />}</Field>
          </div>
        ) : null}
      </div>
      {tab === 'money' ? <Money range={range} /> : null}
      {tab === 'aging' ? <Aging /> : null}
      {tab === 'sales' ? <Sales range={range} /> : null}
      {tab === 'profit' ? <Profit range={range} /> : null}
      {tab === 'vat' ? <Vat /> : null}
      {tab === 'archive' ? <Archive /> : null}
      {tab === 'kra' ? <Kra range={range} /> : null}
    </>
  )
}
