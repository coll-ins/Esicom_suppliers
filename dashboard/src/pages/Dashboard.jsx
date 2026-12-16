import { Link } from 'react-router-dom'
import { Card, Empty, ErrorBox, Loading, PageHeader, Table, dateText, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { kes } from '../lib/money'

const METHOD = { mpesa: 'M-Pesa', cash: 'Cash', bank: 'Bank' }

function Stat({ label, value, sub, to }) {
  const body = (
    <>
      <div className="text-[15px] text-muted">{label}</div>
      <div className="mt-1 font-display text-[26px] font-bold tnum">{value}</div>
      {sub ? <div className="mt-1 text-sm text-muted">{sub}</div> : null}
    </>
  )
  const cls = 'block rounded-[var(--radius-card)] border border-line bg-white p-5'
  return to ? (
    <Link to={to} className={`${cls} transition-colors duration-150 hover:border-blue`}>{body}</Link>
  ) : (
    <div className={cls}>{body}</div>
  )
}

function Queue({ label, count, to, detail }) {
  return (
    <Link to={to} className="flex min-h-16 items-center justify-between gap-3 rounded-[var(--radius-control)] border border-line bg-white px-4 py-3 transition-colors duration-150 hover:border-blue">
      <span>
        <span className="block font-bold">{label}</span>
        {detail ? <span className="block text-sm text-muted">{detail}</span> : null}
      </span>
      <span className={`font-display text-[22px] font-bold tnum ${count ? 'text-navy' : 'text-muted'}`}>{count}</span>
    </Link>
  )
}

export default function Dashboard() {
  const [d, error, reload] = useLoad(() => get('/dashboard/'))
  return (
    <>
      <PageHeader title="Dashboard">Owner view: money, stock and work queues from the ledger.</PageHeader>
      <ErrorBox error={error} onRetry={reload} />
      {!d && !error ? <Loading /> : null}
      {d ? (
        <div className="grid gap-6">
          <div className="text-sm text-muted">Figures for {dateText(d.date)}</div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Sales invoiced today" value={kes(d.today_sales)} to="/reports" />
            <Stat
              label="Payments received today"
              value={kes(d.today_payments.total)}
              sub={Object.entries(d.today_payments.by_method).map(([m, v]) => `${METHOD[m] || m} ${kes(v)}`).join(', ') || 'Nothing yet today'}
              to="/payments"
            />
            <Stat
              label="Owed by customers"
              value={kes(d.customer_balances)}
              sub={`${kes(d.overdue_amount)} overdue on ${d.overdue_count} ${d.overdue_count === 1 ? 'invoice' : 'invoices'}`}
              to="/documents?type=INV&status=overdue"
            />
            <Stat label="Refunds due" value={kes(d.refund_due_total)} sub={`${d.refund_due.length} pending`} />
          </div>

          <Card className="grid gap-3">
            <h2 className="text-[18px]">Money at hand</h2>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <div className="rounded-[var(--radius-control)] bg-pale px-4 py-3">
                <div className="text-sm text-muted">Cash</div>
                <div className="font-display text-[20px] font-bold tnum">{kes(d.account_balances.cash)}</div>
              </div>
              <div className="rounded-[var(--radius-control)] bg-pale px-4 py-3">
                <div className="text-sm text-muted">M-Pesa</div>
                <div className="font-display text-[20px] font-bold tnum">{kes(d.account_balances.mpesa)}</div>
              </div>
              <div className="rounded-[var(--radius-control)] bg-pale px-4 py-3">
                <div className="text-sm text-muted">Bank</div>
                <div className="font-display text-[20px] font-bold tnum">{kes(d.account_balances.bank)}</div>
              </div>
              <div className="rounded-[var(--radius-control)] bg-pale px-4 py-3">
                <div className="text-sm text-muted">Customer deposits held</div>
                <div className="font-display text-[20px] font-bold tnum">{kes(d.account_balances.customer_deposits)}</div>
              </div>
            </div>
          </Card>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            <Queue label="Pending approvals" count={d.pending_approvals} to="/stock" detail="Staff stock events waiting for the owner" />
            <Queue label="Open return cases" count={d.pending_returns} to="/returns" detail="Waiting for inspection or completion" />
            <Queue label="Refunds due" count={d.refund_due.length} to="/returns" detail="Paid cancelled orders to refund" />
            <Queue label="Backorders to buy" count={d.backorders_to_buy} to="/buy-list" detail="Stock shortfalls on customer orders" />
            <Queue label="Supplier issues" count={d.supplier_issues} to="/returns" detail="Faulty returns linked to a supplier" />
            <Queue label="Branding jobs in progress" count={d.pending_branding_jobs} to="/branding" detail="Open, approved or in production" />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="grid content-start gap-2">
              <h2 className="text-[18px]">Low stock</h2>
              {d.low_stock.length ? (
                <Table head={['Product', { label: 'On hand', right: true }, { label: 'Reorder at', right: true }]}>
                  {d.low_stock.map((p) => (
                    <tr key={p.product_id}>
                      <td><Link to={`/stock/${p.product_id}`} className="font-bold text-navy underline">{p.name}</Link></td>
                      <td className="text-right tnum">{p.on_hand}</td>
                      <td className="text-right tnum">{p.reorder_level}</td>
                    </tr>
                  ))}
                </Table>
              ) : <Empty title="Stock is healthy">No product is at or below its reorder level.</Empty>}
            </div>

            <div className="grid content-start gap-2">
              <h2 className="text-[18px]">Refunds due</h2>
              {d.refund_due.length ? (
                <Table head={['Order', { label: 'Cancelled', right: false }, { label: 'Amount', right: true }]}>
                  {d.refund_due.map((r) => (
                    <tr key={r.id}>
                      <td className="font-bold">{r.order_number}</td>
                      <td>{dateText(r.cancelled_at)}</td>
                      <td className="text-right font-bold tnum">{kes(r.amount)}</td>
                    </tr>
                  ))}
                </Table>
              ) : <Empty title="Nothing to refund">No cancelled paid order is waiting for a refund.</Empty>}
              <p className="m-0 text-sm text-muted">Refund write-offs recorded so far: {kes(d.return_writeoffs)}.</p>
            </div>
          </div>
        </div>
      ) : null}
    </>
  )
}
