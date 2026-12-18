import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { ApiError, get, post, setLoggedOutHandler } from './api'

const AuthContext = createContext(null)
const CACHE_KEY = 'esicom.me'
const CACHE_TIME_KEY = 'esicom.me.t'
const MAX_CACHE_AGE = 60 * 60 * 1000 // 1 hour

function readCache() {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    const t = Number(localStorage.getItem(CACHE_TIME_KEY) || 0)
    if (!raw) return null
    if (Date.now() - t > MAX_CACHE_AGE) return null
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function writeCache(me) {
  try {
    if (me) {
      localStorage.setItem(CACHE_KEY, JSON.stringify(me))
      localStorage.setItem(CACHE_TIME_KEY, String(Date.now()))
    } else {
      localStorage.removeItem(CACHE_KEY)
      localStorage.removeItem(CACHE_TIME_KEY)
    }
  } catch {}
}

export function AuthProvider({ children }) {
  const [me, setMe] = useState(() => readCache() ?? undefined)

  const refresh = useCallback(() => get('/auth/me/').then((data) => {
    setMe(data)
    writeCache(data)
  }).catch((err) => {
    // Only log out on real auth failures, not on network/timeout errors.
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
      setMe(null)
      writeCache(null)
    }
    // Otherwise keep the cached value; the user can retry manually.
  }), [])

  useEffect(() => {
    setLoggedOutHandler(() => {
      setMe(null)
      writeCache(null)
    })
    refresh()
  }, [refresh])

  const login = async (email, password) => {
    await post('/auth/login/', { email, password })
    await refresh()
  }
  const logout = async () => {
    await post('/auth/logout/').catch(() => {})
    setMe(null)
    writeCache(null)
  }
  const logoutEverywhere = async () => {
    await post('/auth/logout-all/')
    setMe(null)
    writeCache(null)
  }

  return <AuthContext.Provider value={{ me, login, logout, logoutEverywhere, refresh }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}

export function useIsOwner() {
  return useAuth().me?.role === 'owner'
}