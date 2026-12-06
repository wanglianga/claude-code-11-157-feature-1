import { useEffect, useState, type CSSProperties, type ReactNode } from 'react'

export function Badge({ color = 'gray', children }: { color?: string; children: ReactNode }) {
  return <span className={`badge badge-${color}`}>{children}</span>
}

export function StatusPill({ label, color }: { label: string; color?: string }) {
  return <Badge color={color || 'gray'}>{label}</Badge>
}

export function Card({ title, extra, children, className = '' }: {
  title?: ReactNode; extra?: ReactNode; children: ReactNode; className?: string
}) {
  return (
    <section className={`card ${className}`}>
      {title !== undefined && (
        <header className="card-head">
          <h3>{title}</h3>
          {extra && <div className="card-extra">{extra}</div>}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function Button({ variant = 'primary', size = 'md', ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'success'; size?: 'sm' | 'md'
}) {
  return <button className={`btn btn-${variant} btn-${size}`} {...props} />
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

export function Tabs({ tabs, active, onChange }: {
  tabs: { key: string; label: ReactNode; count?: number }[]
  active: string
  onChange: (key: string) => void
}) {
  return (
    <nav className="tabs">
      {tabs.map((t) => (
        <button key={t.key} className={`tab ${active === t.key ? 'active' : ''}`} onClick={() => onChange(t.key)}>
          {t.label}
          {t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </nav>
  )
}

export function Banner({ kind = 'info', children, style }: { kind?: 'info' | 'warn' | 'error' | 'success'; children: ReactNode; style?: CSSProperties }) {
  return <div className={`banner banner-${kind}`} style={style}>{children}</div>
}

export function Loading({ text = '加载中…' }: { text?: string }) {
  return <div className="loading"><span className="spinner" />{text}</div>
}

export function Empty({ text }: { text: string }) {
  return <div className="empty">{text}</div>
}

export function Modal({ open, title, onClose, children, wide }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  if (!open) return null
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`} onClick={(e) => e.stopPropagation()}>
        <header className="modal-head">
          <h3>{title}</h3>
          <button className="modal-x" onClick={onClose}>×</button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}

export function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="meta-item">
      <span className="meta-label">{label}</span>
      <span className="meta-value">{children}</span>
    </div>
  )
}

export function useAsync<T>(fn: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  const reload = () => setTick((x) => x + 1)
  useEffect(() => {
    let alive = true
    setLoading(true); setError('')
    fn().then((d) => { if (alive) setData(d) })
      .catch((e) => { if (alive) setError(e?.message || String(e)) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { data, error, loading, reload, setData }
}

export function ActionBar({ children }: { children: ReactNode }) {
  return <div className="action-bar">{children}</div>
}
