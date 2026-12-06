import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { get, post, errText, ASG_STATUS_COLOR } from '../api'
import { Banner, Button, Card, Empty, Loading, Modal, StatusPill, useAsync } from '../components/ui'
import { DocText, FigureList } from '../components/Figures'

interface PointDraft { code: string; content: string }

export default function ReviewerDetail() {
  const { id } = useParams()
  const aid = Number(id)
  const nav = useNavigate()
  const a = useAsync<any>(() => get(`/reviewer/assignments/${aid}`), [aid])
  const [notice, setNotice] = useState<{ kind: string; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [reasonOpen, setReasonOpen] = useState<null | 'reject' | 'exit'>(null)

  const run = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true); setNotice(null)
    try { await fn(); setNotice({ kind: 'success', text: ok }); await a.reload() }
    catch (e) { setNotice({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  if (a.loading || !a.data) return <Loading />
  const d = a.data
  const m = d.manuscript

  return (
    <div>
      <div className="crumb"><a href="#/reviewer" onClick={(e) => { e.preventDefault(); nav('/reviewer') }}>← 我的任务</a> / 任务 #{aid}</div>
      <div className="page-head">
        <div className="flex-between">
          <div>
            <h1 style={{ fontSize: 20 }}>{m.title}</h1>
            <p className="mono">{m.code} · 第 {d.round_seq} 轮 · {m.version_label} · 方向：{m.direction}</p>
          </div>
          <StatusPill label={d.status_label} color={ASG_STATUS_COLOR[d.status]} />
        </div>
      </div>

      {notice && <Banner kind={notice.kind === 'success' ? 'success' : 'error'}>{notice.text}</Banner>}

      <Card title="任务操作">
        <div className="kv-inline">
          <span className="small muted">邀请时间 {d.invited_at.replace('T', ' ')}</span>
          <span className="small muted">回复截止 {d.deadline_at.replace('T', ' ')}</span>
          {d.slot_no && <StatusPill label={`正式席位 第 ${d.slot_no} 席`} color="blue" />}
        </div>
        <div className="action-bar">
          {d.can_accept && <Button variant="success" disabled={busy} onClick={() => run(() => post(`/reviewer/assignments/${aid}/accept`, {}), '已接受邀请，获得正式席位')}>接受邀请</Button>}
          {d.can_reject && <Button variant="danger" disabled={busy} onClick={() => setReasonOpen('reject')}>拒绝邀请</Button>}
          {d.can_exit && <Button variant="secondary" disabled={busy} onClick={() => setReasonOpen('exit')}>接受后退出（释放席位）</Button>}
          {d.status === 'submitted' && <Banner kind="success" style={{ marginBottom: 0 }}>报告已提交并归档，原件不可覆写；如需补充请使用下方“补充意见”。</Banner>}
          {d.status === 'withdrawn' && !d.report && <Banner kind="warn">该任务已关闭（{d.reason || '退出/撤稿'}）。您仍可提交一份晚交说明，系统将明确归属并标记为非正规材料，不计入本轮两份有效报告。</Banner>}
          {d.status === 'timed_out' && <Banner kind="error">邀约已超时关闭，不能再接受或提交正式报告。</Banner>}
          {d.status === 'rejected' && <Banner kind="info">您已拒绝该邀请。</Banner>}
          {d.status === 'closed_full' && <Banner kind="warn">最后一席已被其他审稿人获得，本次接受未形成正式任务。</Banner>}
        </div>
      </Card>

      <Card title="匿名正文（不含作者实名与机构）">
        <DocText text={m.content} />
        <hr className="divider" />
        <h4 style={{ marginBottom: 8 }}>图表清单</h4>
        <FigureList figures={m.figures} />
      </Card>

      {!d.report && (d.status === 'accepted' || d.status === 'withdrawn') && (
        <ReportForm aid={aid} late={d.status === 'withdrawn'} busy={busy} onDone={() => a.reload()} setNotice={setNotice} />
      )}

      {d.report && <ReportView report={d.report} aid={aid} onDone={a.reload} />}

      <Modal open={reasonOpen !== null} title={reasonOpen === 'reject' ? '拒绝邀请' : '退出已接受任务'} onClose={() => setReasonOpen(null)}>
        <ReasonInput onCancel={() => setReasonOpen(null)} onSubmit={(reason) => {
          const kind = reasonOpen
          setReasonOpen(null)
          if (kind === 'reject') run(() => post(`/reviewer/assignments/${aid}/reject`, { reason }), '已拒绝邀请，编辑可补邀其他审稿人')
          else run(() => post(`/reviewer/assignments/${aid}/exit`, { reason }), '已退出，席位释放，编辑可补空席')
        }} />
      </Modal>
    </div>
  )
}

function ReasonInput({ onSubmit, onCancel }: { onSubmit: (r: string) => void; onCancel: () => void }) {
  const [reason, setReason] = useState('')
  return (
    <>
      <label className="field"><span className="field-label">原因（可选，记入记录）</span>
        <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus /></label>
      <div className="action-bar">
        <Button variant="secondary" onClick={onCancel}>取消</Button>
        <Button variant="danger" onClick={() => onSubmit(reason.trim() || '个人原因')}>确认</Button>
      </div>
    </>
  )
}

function ReportForm({ aid, late, busy, onDone, setNotice }: {
  aid: number; late: boolean; busy: boolean; onDone: () => void; setNotice: (n: any) => void
}) {
  const [confidential, setConfidential] = useState('')
  const [recommendation, setRecommendation] = useState('')
  const [summary, setSummary] = useState('')
  const [points, setPoints] = useState<PointDraft[]>([{ code: 'P1', content: '' }])
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    if (!summary.trim() || !points.some((p) => p.content.trim())) {
      setNotice({ kind: 'error', text: '请填写可公开总体意见，并至少填写一条逐条意见' })
      return
    }
    setSaving(true)
    try {
      await post(`/reviewer/assignments/${aid}/report`, {
        confidential_note: confidential,
        reviewer_recommendation: recommendation,
        public_summary: summary,
        points: points.filter((p) => p.content.trim()).map((p, i) => ({ code: p.code || `P${i + 1}`, content: p.content })),
      })
      setNotice({ kind: 'success', text: late ? '晚交材料已归档并标注归属（非正规报告）' : '报告已提交，原件归档不可覆写，等待责任编辑审看开放' })
      onDone()
    } catch (e) { setNotice({ kind: 'error', text: errText(e) }) } finally { setSaving(false) }
  }

  return (
    <Card title={late ? '提交晚交说明（任务已关闭，将记为非正规材料）' : '提交评审报告'}>
      <div className="grid-2">
        <div className="confidential-box">
          <div className="cb-title">🔒 保密栏 · 仅责任编辑 / 主编可见</div>
          <label className="field"><span className="field-label">给编辑的保密意见（不会开放给作者）</span>
            <textarea rows={6} value={confidential} onChange={(e) => setConfidential(e.target.value)}
              placeholder="如：资质与回避核验、对分歧的私下判断、不希望作者看到的说明……" /></label>
          <label className="field"><span className="field-label">您的个人处理倾向（供编辑参考，不自动定案）</span>
            <select value={recommendation} onChange={(e) => setRecommendation(e.target.value)}>
              <option value="">不填写</option>
              <option value="accept">接收</option>
              <option value="minor_revise">小修</option>
              <option value="major_revise">大修</option>
              <option value="reject">拒稿</option>
            </select></label>
        </div>
        <div className="public-box">
          <div className="pb-title">可发作者栏 · 经编辑审看后逐份开放</div>
          <label className="field"><span className="field-label">公开总体意见 *</span>
            <textarea rows={4} value={summary} onChange={(e) => setSummary(e.target.value)} /></label>
          <span className="field-label">逐条意见 *（作者将逐条回应）</span>
          {points.map((p, i) => (
            <div key={i} style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
              <input style={{ width: 64 }} value={p.code} onChange={(e) => {
                const n = [...points]; n[i] = { ...n[i], code: e.target.value }; setPoints(n)
              }} />
              <textarea rows={2} placeholder={`意见 ${p.code} 内容……`} value={p.content}
                onChange={(e) => { const n = [...points]; n[i] = { ...n[i], content: e.target.value }; setPoints(n) }} />
              <Button size="sm" variant="ghost" onClick={() => setPoints(points.filter((_, j) => j !== i))}>删</Button>
            </div>
          ))}
          <Button size="sm" variant="secondary" onClick={() => setPoints([...points, { code: `P${points.length + 1}`, content: '' }])}>＋ 增加一条意见</Button>
        </div>
      </div>
      <div className="action-bar">
        <Button variant="success" disabled={saving || busy} onClick={submit}>{saving ? '提交中…' : late ? '提交晚交材料' : '提交报告（不可覆写）'}</Button>
      </div>
    </Card>
  )
}

function ReportView({ report, aid, onDone }: { report: any; aid: number; onDone: () => void }) {
  const [pub, setPub] = useState('')
  const [conf, setConf] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')

  const addSupplement = async () => {
    if (!pub.trim() && !conf.trim()) { setMsg('补充意见内容不能为空'); return }
    setBusy(true); setMsg('')
    try {
      await post(`/reviewer/reports/${report.id}/supplements`, { public_text: pub, confidential_note: conf })
      setPub(''); setConf(''); setMsg('补充意见已另留记录，等待编辑审看开放'); onDone()
    } catch (e) { setMsg(errText(e)) } finally { setBusy(false) }
  }

  return (
    <Card title="我的报告（原件已归档，不可覆写）" extra={<StatusPill label={report.formal ? '正式报告' : '非正规材料'} color={report.formal ? 'green' : 'orange'} />}>
      {!report.formal && <Banner kind="warn">{report.late_attribution || report.invalidated_reason}</Banner>}
      <div className="confidential-box">
        <div className="cb-title">🔒 我的保密栏（仅编辑/主编可见）</div>
        <p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{report.confidential_note || '（无）'}</p>
        {report.reviewer_recommendation && <div className="small mt-8">个人倾向：{report.reviewer_recommendation}</div>}
      </div>
      <div className="public-box">
        <div className="pb-title">可发作者栏</div>
        <p style={{ whiteSpace: 'pre-wrap' }}>{report.public_summary}</p>
        {report.points.map((p: any) => (
          <div className="point" key={p.id}><span className="point-code">{p.code}</span><span className="point-content">{p.content}</span></div>
        ))}
      </div>

      {report.supplements?.length > 0 && (
        <>
          <h4 style={{ margin: '14px 0 8px' }}>补充意见记录</h4>
          {report.supplements.map((s: any) => (
            <div key={s.id} className="opinion" style={{ marginBottom: 8 }}>
              <div className="opinion-body">
                <p className="small"><strong>公开：</strong>{s.public_text || '（无）'} <StatusPill label={s.release_state === 'released' ? '已开放作者' : '待编辑开放'} color={s.release_state === 'released' ? 'blue' : 'orange'} /></p>
                {s.confidential_note && <p className="small" style={{ color: 'var(--red)' }}><strong>保密：</strong>{s.confidential_note}</p>}
              </div>
            </div>
          ))}
        </>
      )}

      <hr className="divider" />
      <h4 style={{ marginBottom: 8 }}>追加补充意见（另留记录，不修改原件）</h4>
      {msg && <Banner kind={msg.includes('已') ? 'success' : 'error'}>{msg}</Banner>}
      <div className="grid-2">
        <textarea rows={3} placeholder="补充的可公开意见……" value={pub} onChange={(e) => setPub(e.target.value)} />
        <textarea rows={3} placeholder="补充的保密意见（可选）……" value={conf} onChange={(e) => setConf(e.target.value)} />
      </div>
      <div className="action-bar"><Button size="sm" variant="primary" disabled={busy} onClick={addSupplement}>提交补充意见</Button></div>
    </Card>
  )
}
