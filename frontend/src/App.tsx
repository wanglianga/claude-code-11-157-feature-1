import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from './auth'
import { Button } from './components/ui'
import Login from './pages/Login'
import CalendarPage from './pages/CalendarPage'
import AuthorDashboard from './pages/AuthorDashboard'
import AuthorDetail from './pages/AuthorDetail'
import EditorDashboard from './pages/EditorDashboard'
import EditorDetail from './pages/EditorDetail'
import ReviewerDashboard from './pages/ReviewerDashboard'
import ReviewerDetail from './pages/ReviewerDetail'
import ChiefDashboard from './pages/ChiefDashboard'
import ChiefWorkspace from './pages/ChiefWorkspace'

const HOME_BY_ROLE: Record<string, string> = {
  author: '/author',
  editor: '/editor',
  reviewer: '/reviewer',
  chief: '/chief',
}

function TopNav() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  if (!user) return null
  const links: { to: string; label: string; roles: string[] }[] = [
    { to: HOME_BY_ROLE[user.role], label: '我的工作台', roles: [user.role] },
    { to: '/calendar', label: '模拟日历 / 时间线', roles: ['author', 'editor', 'reviewer', 'chief'] },
  ]
  return (
    <header className="topbar">
      <div className="brand-mark">
        <span className="brand-seal">图</span>
        <span>图情学报 · 编务平台</span>
      </div>
      <nav className="topnav">
        {links.filter((l) => l.roles.includes(user.role)).map((l) => (
          <a key={l.to} href={`#${l.to}`} className={loc.pathname.startsWith(l.to) && l.to !== '/calendar' ? 'active' : loc.pathname === l.to ? 'active' : ''}>
            {l.label}
          </a>
        ))}
      </nav>
      <div className="topuser">
        <div>
          <div className="uname">{user.display_name}</div>
          <div className="urole">{user.role_label} · {user.institution || user.username}</div>
        </div>
        <Button size="sm" variant="ghost" style={{ color: '#fff', border: '1px solid rgba(255,255,255,.25)' }}
          onClick={async () => { await logout(); nav('/login') }}>
          退出
        </Button>
      </div>
    </header>
  )
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <TopNav />
      <main className="main">{children}</main>
      <div className="footer-note">
        本地虚构演示系统 · 账号 / 正文 / 图表 / 机构均为虚构 · 不连接邮箱或论文数据库 · 不做自动学术评价
      </div>
    </div>
  )
}

function RequireAuth({ children, roles }: { children: ReactNode; roles?: string[] }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Shell><div className="loading"><span className="spinner" />正在恢复登录…</div></Shell>
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />
  if (roles && !roles.includes(user.role)) return <Navigate to={HOME_BY_ROLE[user.role] || '/login'} replace />
  return <Shell>{children}</Shell>
}

function HomeRedirect() {
  const { user, loading } = useAuth()
  if (loading) return <div className="loading"><span className="spinner" />加载中…</div>
  if (!user) return <Navigate to="/login" replace />
  return <Navigate to={HOME_BY_ROLE[user.role] || '/login'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/calendar" element={<RequireAuth><CalendarPage /></RequireAuth>} />

      <Route path="/author" element={<RequireAuth roles={['author']}><AuthorDashboard /></RequireAuth>} />
      <Route path="/author/manuscripts/:id" element={<RequireAuth roles={['author']}><AuthorDetail /></RequireAuth>} />

      <Route path="/editor" element={<RequireAuth roles={['editor']}><EditorDashboard /></RequireAuth>} />
      <Route path="/editor/manuscripts/:id" element={<RequireAuth roles={['editor']}><EditorDetail /></RequireAuth>} />

      <Route path="/reviewer" element={<RequireAuth roles={['reviewer']}><ReviewerDashboard /></RequireAuth>} />
      <Route path="/reviewer/assignments/:id" element={<RequireAuth roles={['reviewer']}><ReviewerDetail /></RequireAuth>} />

      <Route path="/chief" element={<RequireAuth roles={['chief']}><ChiefDashboard /></RequireAuth>} />
      <Route path="/chief/manuscripts/:id" element={<RequireAuth roles={['chief']}><ChiefWorkspace /></RequireAuth>} />

      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  )
}
