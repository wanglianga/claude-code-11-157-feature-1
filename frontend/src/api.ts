// 极简 API 客户端：令牌存 localStorage，所有请求走 /api（开发期 Vite 代理，生产同源）

const TOKEN_KEY = 'jplatform_token'
const USER_KEY = 'jplatform_user'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}
export function saveSession(token: string, user: UserInfo) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}
export function clearSession() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}
export function getStoredUser(): UserInfo | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as UserInfo) : null
  } catch {
    return null
  }
}

export interface UserInfo {
  id: number
  username: string
  role: 'author' | 'editor' | 'reviewer' | 'chief'
  role_label: string
  display_name: string
  institution: string
  title?: string
  expertise?: string[]
  is_active?: boolean
}

export class ApiError extends Error {
  status: number
  detail: any
  constructor(status: number, detail: any) {
    super(typeof detail === 'string' ? detail : '请求失败')
    this.status = status
    this.detail = detail
  }
}

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const resp = await fetch(`/api${path}`, { ...options, headers })
  const text = await resp.text()
  let data: any = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = text
  }
  if (!resp.ok) {
    if (resp.status === 401) {
      clearSession()
      if (!location.hash.startsWith('#/login')) location.hash = '#/login'
    }
    throw new ApiError(resp.status, data?.detail ?? data)
  }
  return data as T
}

export const post = <T = any>(path: string, body?: any) =>
  api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
export const put = <T = any>(path: string, body?: any) =>
  api<T>(path, { method: 'PUT', body: body === undefined ? undefined : JSON.stringify(body) })
export const get = <T = any>(path: string) => api<T>(path)

export function errText(e: unknown): string {
  if (e instanceof ApiError) {
    if (typeof e.detail === 'string') return e.detail
    if (Array.isArray(e.detail?.errors)) return e.detail.errors.map((x: any) => x.msg).join('；')
    try {
      return JSON.stringify(e.detail)
    } catch {
      return e.message
    }
  }
  return e instanceof Error ? e.message : String(e)
}

// ---- 展示用中文映射 ----
export const MS_STATUS_COLOR: Record<string, string> = {
  submitted: 'gray', anonymity_fix: 'orange', reviewing: 'blue',
  revision_requested: 'orange', accepted: 'green', rejected: 'red', withdrawn: 'gray',
}
export const ASG_STATUS_COLOR: Record<string, string> = {
  pending: 'orange', accepted: 'blue', submitted: 'green', rejected: 'red',
  timed_out: 'gray', withdrawn: 'gray', closed_full: 'gray',
}
export const DECISION_COLOR: Record<string, string> = {
  accept: 'green', minor_revise: 'orange', major_revise: 'orange', reject: 'red',
}
export const DECISION_LABELS: Record<string, string> = {
  accept: '接收', minor_revise: '小修后接收', major_revise: '大修后再审', reject: '拒稿',
}
export const RECOMMEND_LABELS: Record<string, string> = {
  accept: '接收', revise: '返修', reject: '拒稿',
}
export const CHANGE_KIND_LABELS: Record<string, string> = {
  add_author: '增加作者', remove_author: '删除作者', reorder: '调整署序',
  change_corresponding: '更换通讯作者', affiliation_fix: '机构更正',
}
export const CHANGE_STATUS_COLOR: Record<string, string> = {
  draft: 'gray', collecting: 'orange', package_open: 'blue', applied: 'green',
  cancelled: 'gray', rejected: 'red', withdrawn: 'gray',
}
export const PKG_STATUS_COLOR: Record<string, string> = {
  draft: 'gray', awaiting_signatures: 'orange', all_confirmed: 'blue',
  changes_pending: 'blue', applied: 'green', superseded: 'gray',
  cancelled: 'gray', rejected: 'red', withdrawn: 'gray', lapsed: 'gray',
}
export function decisionLabel(v: string | null | undefined): string {
  return (v && DECISION_LABELS[v]) || v || ''
}
export function recommendLabel(v: string | null | undefined): string {
  return (v && RECOMMEND_LABELS[v]) || v || ''
}
