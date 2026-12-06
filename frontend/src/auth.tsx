import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { get, getStoredUser, clearSession, saveSession, type UserInfo } from './api'

interface AuthCtx {
  user: UserInfo | null
  loading: boolean
  login: (username: string, password: string) => Promise<UserInfo>
  logout: () => Promise<void>
  refresh: () => Promise<void>
}

const Ctx = createContext<AuthCtx>(null as any)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(getStoredUser())
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    get<{ user: UserInfo }>('/auth/me')
      .then((d) => {
        setUser(d.user)
        saveSession(localStorage.getItem('jplatform_token') || '', d.user)
      })
      .catch(() => { clearSession(); setUser(null) })
      .finally(() => setLoading(false))
  }, [])

  const login = async (username: string, password: string) => {
    const d = await postLogin(username, password)
    saveSession(d.token, d.user)
    setUser(d.user)
    return d.user
  }
  const logout = async () => {
    try { await fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${localStorage.getItem('jplatform_token')}` } }) } catch { /* ignore */ }
    clearSession()
    setUser(null)
  }
  const refresh = async () => {
    const d = await get<{ user: UserInfo }>('/auth/me')
    setUser(d.user)
  }

  return <Ctx.Provider value={{ user, loading, login, logout, refresh }}>{children}</Ctx.Provider>
}

import { post } from './api'
function postLogin(username: string, password: string) {
  return post<{ token: string; user: UserInfo }>('/auth/login', { username, password })
}

export function useAuth() {
  return useContext(Ctx)
}
