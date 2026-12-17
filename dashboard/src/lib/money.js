// Same rules as backend/ledger/money.py: whole shillings, VAT per line rounded half up.

const fmt = new Intl.NumberFormat('en-KE', { maximumFractionDigits: 0 })

export function kes(amount) {
  return `KES ${fmt.format(amount || 0)}`
}

export function num(amount) {
  return fmt.format(amount || 0)
}

export function lineAmount(qty, unitPrice) {
  return qty * unitPrice
}

// Integer maths so 0.5 always rounds up and floating point never drifts.
export function lineVat(amount, taxTreatment, percent = 16, priceIncludesVat = false) {
  if (taxTreatment !== 'standard_rated') return 0
  const denominator = priceIncludesVat ? 100 + percent : 100
  return Math.floor((amount * percent + denominator / 2) / denominator)
}

export function saleTotals(lines, percent = 16) {
  let subtotal = 0
  let vat = 0
  for (const line of lines) {
    const enteredAmount = lineAmount(line.qty, line.unitPrice)
    const priceIncludesVat = line.priceIncludesVat ?? true
    const tax = line.applyVat
      ? lineVat(enteredAmount, line.taxTreatment, line.taxRate ?? percent, priceIncludesVat)
      : 0
    subtotal += line.applyVat && priceIncludesVat ? enteredAmount - tax : enteredAmount
    vat += tax
  }
  return {
    subtotal,
    vat,
    total: subtotal + vat,
    showVat: lines.some((l) => l.applyVat && l.taxTreatment === 'standard_rated'),
  }
}
