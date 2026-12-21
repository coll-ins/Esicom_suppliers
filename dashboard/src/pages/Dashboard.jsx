import { Link } from 'react-router-dom'
import { RefundDueTable } from '../components/RefundDue'
import { Empty, ErrorBox, Loading, PageHeader, Stat, Table, TraceLine, dateText, useLoad } from '../components/ui'
import { get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { can } from '../lib/permissions'
import { kes } from '../lib/money'

const METHOD = { mpesa: 'M-Pesa', cash: 'Cash', bank: 'Bank' }

function Queue({ label, count, to, detail }) {
  return (
    <Link to={to} className="trace lift relative flex aspect-square flex-col justify-between gap-2 rounded-[var(--radius-card)] border border-line bg-white p-3 transition-colors duration-150 hover:border-blue sm:p-[18px]">
      <span className="text-[13px] font-bold leading-tight sm:text-[15px]">{label}</span>
      <span>
        <span className={`block font-display text-[26px] font-bold leading-none tnum sm:text-[38px] ${count ? 'text-navy' : 'text-muted'}`}>{count}</span>
        {detail ? <span className="mt-1 block text-[11px] leading-snug text-muted sm:mt-1.5 sm:text-[13px]">{detail}</span> : null}
      </span>
      <TraceLine />
    </Link>
  )
}

export default function Dashboard() {
  const { me } = useAuth()
  const [d, error, reload] = useLoad(() => get('/dashboard/'))
  const canRefund = can(me, 'refund.approve')
  return (
    <>
      <PageHeader title="Dashboard">Owner view: money, stock and work queues from the ledger.</PageHeader>
      <ErrorBox error={error} onRetry={reload} />
      {!d && !error ? <Loading /> : null}
      {d ? (
        <div className="grid gap-6">
          <div className="text-sm text-muted">Figures for {dateText(d.date)}</div>

          <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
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

          <div className="grid gap-2">
            <h2 className="text-[18px]">Money at hand</h2>
            <div className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
              <Stat label="Cash" value={kes(d.account_balances.cash)} />
              <Stat label="M-Pesa" value={kes(d.account_balances.mpesa)} />
              <Stat label="Bank" value={kes(d.account_balances.bank)} />
              <Stat label="Customer deposits held" value={kes(d.account_balances.customer_deposits)} />
            </div>
          </div>

          <div className="grid gap-2">
            <h2 className="text-[18px]">Work queues</h2>
            <div className="grid max-w-lg grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:max-w-none lg:grid-cols-6">
            <Queue label="Pending approvals" count={d.pending_approvals} to="/stock" detail="Staff stock events waiting for the owner" />
            <Queue label="Open return cases" count={d.pending_returns} to="/returns" detail="Waiting for inspection or completion" />
            <Queue label="Refunds due" count={d.refund_due.length} to="/returns" detail="Paid cancelled orders to refund" />
            <Queue label="Backorders to buy" count={d.backorders_to_buy} to="/buy-list" detail="Stock shortfalls on customer orders" />
            <Queue label="Supplier issues" count={d.supplier_issues} to="/returns" detail="Faulty returns linked to a supplier" />
            <Queue label="Branding jobs in progress" count={d.pending_branding_jobs} to="/branding" detail="Open, approved or in production" />
            </div>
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
                <RefundDueTable rows={d.refund_due} canRefund={canRefund} onChanged={reload} />
              ) : <Empty title="Nothing to refund">No cancelled paid order is waiting for a refund.</Empty>}
              <p className="m-0 text-sm text-muted">Refund write-offs recorded so far: {kes(d.return_writeoffs)}.</p>
            </div>
          </div>
        </div>
      ) : null}
    </>
  )
}
