import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post, errText, MS_STATUS_COLOR } from '../api'
import { Banner, Button, Card, Empty, Loading, Modal, StatusPill, useAsync } from '../components/ui'

interface ManuscriptItem {
  id: number; code: string; title: string; direction: string; status: string; status_label: string
  created_at: string; updated_at: string; has_revision_package: boolean; revision_status: string | null
  latest_decision: { decision: string; decision_label: string; issued_at: string } | null
}

export default function AuthorDashboard() {
  const nav = useNavigate()
  const { data, loading, error, reload } = useAsync<{ manuscripts: ManuscriptItem[] }>(
    () => get('/author/manuscripts'), []
  )
  const [showNew, setShowNew] = useState(false)

  return (
    <div>
      <div className="page-head flex-between">
        <div>
          <h1>通讯作者工作台</h1>
          <p>我的投稿、匿名补正、逐份开放的评审意见、准备稿与逐点正式回复。</p>
        </div>
        <Button onClick={() => setShowNew(true)}>＋ 新建投稿</Button>
      </div>

      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : !data?.manuscripts.length ? <Empty text="还没有投稿，点击右上角“新建投稿”开始。" /> : (
        <div className="item-list">
          {data.manuscripts.map((m) => (
            <div key={m.id} className="item-card" onClick={() => nav(`/author/manuscripts/${m.id}`)}>
              <div className="ic-top">
                <div>
                  <div className="small muted mono">{m.code} · {m.direction}</div>
                  <div className="ic-title">{m.title}</div>
                </div>
                <StatusPill label={m.status_label} color={MS_STATUS_COLOR[m.status]} />
              </div>
              <div className="ic-meta">
                <span>投稿时间（模拟）：{m.created_at.replace('T', ' ')}</span>
                {m.latest_decision && <span>最近决定：{m.latest_decision.decision_label}（{m.latest_decision.issued_at.slice(0, 10)}）</span>}
                {m.revision_status === 'draft' && <span>返修回复：草稿未提交</span>}
                {m.revision_status === 'submitted' && <span>返修：已提交新轮</span>}
              </div>
              <div className="ic-tags">
                <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); nav(`/author/manuscripts/${m.id}`) }}>
                  进入稿件详情 →
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <NewSubmissionModal open={showNew} onClose={() => setShowNew(false)} onCreated={(id) => { setShowNew(false); reload(); nav(`/author/manuscripts/${id}`) }} />
    </div>
  )
}

function NewSubmissionModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (id: number) => void }) {
  const [title, setTitle] = useState('')
  const [direction, setDirection] = useState('信息可视化与学术传播')
  const [abstract, setAbstract] = useState('')
  const [content, setContent] = useState('')
  const [figures, setFigures] = useState([{ label: '图1', title: '', caption: '' }])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    setErr('')
    if (!title.trim() || content.trim().length < 10) { setErr('标题必填，匿名正文至少 10 字'); return }
    setBusy(true)
    try {
      const d = await post<{ id: number }>('/author/manuscripts', {
        title, direction, abstract, content,
        figures: figures.filter((f) => f.label.trim() || f.title.trim()),
      })
      onCreated(d.id)
    } catch (e) { setErr(errText(e)) } finally { setBusy(false) }
  }

  return (
    <Modal open={open} title="新建投稿（实名信息取自账号，正文须匿名）" onClose={onClose} wide>
      {err && <Banner kind="error">{err}</Banner>}
      <div className="form-row">
        <label className="field"><span className="field-label">稿件标题 *</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="虚构论文标题" /></label>
        <label className="field"><span className="field-label">研究方向 *</span>
          <input value={direction} onChange={(e) => setDirection(e.target.value)} /></label>
      </div>
      <label className="field"><span className="field-label">摘要</span>
        <textarea rows={3} value={abstract} onChange={(e) => setAbstract(e.target.value)} /></label>
      <label className="field"><span className="field-label">匿名正文 *（请勿出现实名、机构、邮箱、电话、致谢身份）</span>
        <textarea rows={10} value={content} onChange={(e) => setContent(e.target.value)} placeholder="粘贴或撰写匿名正文……" /></label>
      <div className="field">
        <span className="field-label">图表清单</span>
        {figures.map((f, i) => (
          <div key={i} className="form-row" style={{ marginBottom: 6 }}>
            <input placeholder="编号（图1/表1）" value={f.label} onChange={(e) => {
              const n = [...figures]; n[i] = { ...n[i], label: e.target.value }; setFigures(n)
            }} />
            <input placeholder="图表标题" value={f.title} onChange={(e) => {
              const n = [...figures]; n[i] = { ...n[i], title: e.target.value }; setFigures(n)
            }} />
            <input placeholder="图注/说明" value={f.caption} onChange={(e) => {
              const n = [...figures]; n[i] = { ...n[i], caption: e.target.value }; setFigures(n)
            }} />
          </div>
        ))}
        <Button size="sm" variant="ghost" onClick={() => setFigures([...figures, { label: '', title: '', caption: '' }])}>＋ 添加一项图表</Button>
      </div>
      <div className="action-bar">
        <Button variant="secondary" onClick={onClose}>取消</Button>
        <Button disabled={busy} onClick={submit}>{busy ? '提交中…' : '保存投稿并等待匿名检查'}</Button>
      </div>
    </Modal>
  )
}
