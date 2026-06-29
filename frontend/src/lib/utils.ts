import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** Placeholder for missing / non-finite values so one bad field can't render "€NaNM". */
export const EMPTY = '—'

/** True only for real, finite numbers (rejects NaN, ±Infinity, null, undefined). */
const isFiniteNum = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n)

export const eur = (n: number, d = 0) =>
  isFiniteNum(n)
    ? '€' + n.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
    : EMPTY

export const eurM = (n: number) => {
  if (!isFiniteNum(n)) return EMPTY
  const a = Math.abs(n)
  const sign = n < 0 ? '-' : ''
  if (a >= 100_000) return sign + '€' + (a / 1e6).toLocaleString('en-US', { maximumFractionDigits: 1 }) + 'M'
  if (a >= 1_000) return sign + '€' + (a / 1e3).toLocaleString('en-US', { maximumFractionDigits: 0 }) + 'K'
  return sign + '€' + Math.round(a)
}

export const eurMSavings = (n: number) => {
  if (!isFiniteNum(n)) return EMPTY
  if (n === 0) return '€0'
  const sign = n > 0 ? '+' : '-'
  const a = Math.abs(n)
  if (a >= 100_000) return sign + '€' + (a / 1e6).toLocaleString('en-US', { maximumFractionDigits: 1 }) + 'M'
  if (a >= 1_000) return sign + '€' + (a / 1e3).toLocaleString('en-US', { maximumFractionDigits: 0 }) + 'K'
  return sign + '€' + Math.round(a)
}

export const tons = (n: number) => {
  if (!isFiniteNum(n)) return EMPTY
  const a = Math.abs(n)
  if (a >= 1e6) return (n / 1e6).toLocaleString('en-US', { maximumFractionDigits: 2 }) + ' Mt'
  if (a >= 1000) return (n / 1000).toLocaleString('en-US', { maximumFractionDigits: 1 }) + 'k t'
  return Math.round(n) + ' t'
}

export const pct = (n: number) => (isFiniteNum(n) ? (n > 0 ? '+' : '') + n.toFixed(1) + '%' : EMPTY)
