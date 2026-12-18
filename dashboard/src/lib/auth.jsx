import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { get, post, setLoggedOutHandler } from './api'

const AuthContext = createContext(null)
const CACHE_KEY = 'esicom.me'

function readCache() {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function writeCache(me) {
  try {
    if (me) localStorage.setItem(CACHE_KEY, JSON.stringify(me))
    else localStorage.removeItem(CACHE_KEY)
  } catch {}
}

export function AuthProvider({ children }) {
  const [me, setMe] = useState(() => readCache() ?? undefined)

  const refresh = useCallback(() => get('/auth/me/').then((data) => {
    setMe(data)
    writeCache(data)
  }).catch(() => {
    setMe(null)
    writeCache(null)
  }), [])

  useEffect(() => {
    setLoggedOutHandler(() => {
      setMe(null)
      writeCache(null)
    })
    // Revalidate in the background even if we had a cached value.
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