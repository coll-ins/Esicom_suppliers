import { describe, expect, it } from 'vitest'
import { kes, lineVat, saleTotals } from './money'

describe('sale totals', () => {
  it('rounds VAT per line to the whole shilling, like the backend', () => {
    expect(lineVat(17998, 'standard_rated')).toBe(2880) // 2879.68
    expect(lineVat(103, 'standard_rated')).toBe(16) // 16.48
    expect(lineVat(97, 'standard_rated')).toBe(16) // 15.52
    expect(lineVat(3, 'standard_rated')).toBe(0) // 0.48
    expect(lineVat(10000, 'exempt')).toBe(0)
  })

  it('adds lines, VAT and exempt items', () => {
    const t = saleTotals([
      { qty: 10, unitPrice: 650, taxTreatment: 'standard_rated' },
      { qty: 20, unitPrice: 1150, taxTreatment: 'standard_rated' },
      { qty: 2, unitPrice: 8999, taxTreatment: 'standard_rated' },
      { qty: 50, unitPrice: 45, taxTreatment: 'exempt' },
    ].map((line) => ({ ...line, applyVat: true, priceIncludesVat: false })))
    expect(t).toEqual({ subtotal: 49748, vat: 7600, total: 57348, showVat: true })
  })

  it('rounds per line, not on the total', () => {
    const t = saleTotals([
      { qty: 1, unitPrice: 3, taxTreatment: 'standard_rated' },
      { qty: 1, unitPrice: 3, taxTreatment: 'standard_rated' },
      { qty: 1, unitPrice: 3, taxTreatment: 'standard_rated' },
    ].map((line) => ({ ...line, applyVat: true, priceIncludesVat: false })))
    expect(t.vat).toBe(0)
    expect(t.total).toBe(9)
  })

  it('hides the VAT row when every line is non-standard-rated', () => {
    expect(saleTotals([{ qty: 50, unitPrice: 45, taxTreatment: 'not_charged' }]).showVat).toBe(false)
  })

  it('uses the configured VAT rate', () => {
    expect(saleTotals([{ qty: 1, unitPrice: 1000, taxTreatment: 'standard_rated', applyVat: true, priceIncludesVat: false }], 8).total).toBe(1080)
  })

  it('extracts VAT from an inclusive agreed price when requested', () => {
    expect(saleTotals([{ qty: 1, unitPrice: 754, taxTreatment: 'standard_rated', applyVat: true }])).toEqual({
      subtotal: 650, vat: 104, total: 754, showVat: true,
    })
  })

  it('does not charge VAT on standard-rated items unless the customer requested it', () => {
    expect(saleTotals([{ qty: 1, unitPrice: 754, taxTreatment: 'standard_rated' }])).toEqual({
      subtotal: 754, vat: 0, total: 754, showVat: false,
    })
  })

  it('formats whole shillings with commas', () => {
    expect(kes(57348)).toBe('KES 57,348')
  })
})
