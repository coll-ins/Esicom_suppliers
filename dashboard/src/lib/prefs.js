// Small remembered choices so repeat actions need fewer taps.
const PREFIX = 'esicom.'

export function lastChoice(key, fallback) {
  try {
    if (typeof localStorage === 'undefined') return fallback
    const value = localStorage.getItem(PREFIX + key)
    return value === null ? fallback : value
  } catch {
    return fallback
  }
}

export function rememberChoice(key, value) {
  try {
    if (typeof localStorage === 'undefined') return
    localStorage.setItem(PREFIX + key, String(value))
  } catch {
    // Private mode or full storage: defaults still work.
  }
}
