import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { get, post, errText, ASG_STATUS_COLOR, DECISION_LABELS } from '../api'
import { Banner, Button, Card, Empty, Loading, Modal, StatusPill, Tabs, useAsync } from '../components/ui'
import { DocText, FigureList } from '../components/Figures'
import { ApprovedVsProposed, EditorPackagePanel } from '../components/Authorship'

type TabKey = 'overview' | 'candidates' | 'reports' | 'recommend' | 'authorship'

const REC_LABEL: Record<string, string> = { accept: '接收倾向', minor_revise: '小修', major_revise: '大修', reject: '拒稿' }

export default function EditorDetail() {
  const { id } = useParams()
  const mid = Number(id)
  const nav = useNavigate()
  const [tab, setTab] = useState<TabKey>('overview')
  const m = useAsync<any>(() => get(`/editor/manuscripts/${mid}`), [mid])
  const [roundId, setRoundId] = useState<number | null>(null)
  const [notice, setNotice] = useState<{ kind: string; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [reasonModal, setReasonModal] = useState<{ title: string; onSubmit: (r: string) => Promise<void> } | null>(null)

  useEffect(() => {
    if (m.data && roundId === null && m.data.rounds.length) setRoundId(m.data.rounds[m.data.rounds.length - 1].id)
  }, [m.data, roundId])

  const run = async (fn: () => Promise<any>, ok?: string) => {
    setBusy(true); setNotice(null)
    try { await fn(); if (ok) setNotice({ kind: 'success', text: ok }); await m.reload() }
    catch (e) { setNotice({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  if (m.loading || !m.data) return <Loading />
  const d = m.data
  const round = d.rounds.find((r: any) => r.id === roundId) || d.rounds[d.rounds.length - 1] || null

  return (
    <div>
      <div className="crumb"><a href="#/editor" onClick={(e) => { e.preventDefault(); nav('/editor') }}>← 稿件队列</a> / {d.code}</div>
      <div className="page-head">
        <div className="flex-between">
          <div>
            <h1 style={{ fontSize: 20 }}>{d.title}</h1>
            <p className="mono">{d.code} · {d.direction} · 当前责任编辑：{d.responsible_editor?.display_name}</p>
          </div>
          <StatusPill label={d.status_label} color={d.status === 'reviewing' ? 'blue' : d.status === 'revision_requested' ? 'orange' : d.status === 'accepted' ? 'green' : d.status === 'rejected' ? 'red' : 'gray'} />
        </div>
      </div>

      {notice && <Banner kind={notice.kind === 'success' ? 'success' : 'error'}>{notice.text}</Banner>}
      {m.error && <Banner kind="error">{m.error}</Banner>}

      <Tabs active={tab} onChange={(k) => setTab(k as TabKey)} tabs={[
        { key: 'overview', label: '匿名检查与稿件' },
        { key: 'candidates', label: '候选核准 / 邀约席位', count: round?.assignments?.length },
        { key: 'reports', label: '报告审看 / 逐份发放', count: round?.reports?.length },
        { key: 'recommend', label: '处理建议 / 决定跟踪' },
        { key: 'authorship', label: '署名变更办理', count: (d.authorship?.collecting_requests?.length || d.authorship?.open_package) ? 1 : undefined },
      ]} />

      {tab === 'overview' && <OverviewTab d={d} run={run} busy={busy} />}
      {tab === 'candidates' && (
        <CandidatesTab d={d} round={round} roundId={round?.id ?? null} setRoundId={setRoundId} run={run} busy={busy}
          askReason={(title, cb) => setReasonModal({ title, onSubmit: cb })} />
      )}
      {tab === 'reports' && <ReportsTab round={round} run={run} busy={busy} />}
      {tab === 'recommend' && <RecommendTab d={d} round={round} run={run} busy={busy} />}
      {tab === 'authorship' && (
        <div>
          <ApprovedVsProposed authorship={d.authorship} />
          <EditorPackagePanel mid={mid} authorship={d.authorship} onChanged={m.reload} />
        </div>
      )}

      <Modal open={!!reasonModal} title={reasonModal?.title || ''} onClose={() => setReasonModal(null)}>
        <ReasonForm onCancel={() => setReasonModal(null)} onSubmit={async (reason) => {
          const cb = reasonModal?.onSubmit
          setReasonModal(null)
          if (cb) await cb(reason)
        }} />
      </Modal>
    </div>
  )
}

function ReasonForm({ onSubmit, onCancel }: { onSubmit: (r: string) => void; onCancel: () => void }) {
  const [reason, setReason] = useState('')
  return (
    <>
      <label className="field"><span className="field-label">原因 / 说明（记入时间线与任务记录）</span>
        <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus /></label>
      <div className="action-bar">
        <Button variant="secondary" onClick={onCancel}>取消</Button>
        <Button variant="danger" onClick={() => onSubmit(reason.trim() || '责任编辑操作')}>确认</Button>
      </div>
    </>
  )
}

/* ---------------- 概览 + 匿名检查 ---------------- */
function OverviewTab({ d, run, busy }: { d: any; run: any; busy: boolean }) {
  const [findings, setFindings] = useState<any[] | null>(null)
  const [comment, setComment] = useState('')
  const inInitialGate = (d.status === 'submitted' || d.status === 'anonymity_fix') && d.rounds.length === 0
  const gateRound = d.rounds.filter((r: any) => r.status === 'anonymity_check' && !r.anonymity_passed).pop()

  const scan = async () => {
    const r = await get<any>(`/editor/manuscripts/${d.id}/anonymity-scan`)
    setFindings(r.findings)
  }

  return (
    <div className="grid-main-side">
      <div>
        <Card title="作者实名与机构（仅编务可见，绝不发给审稿账号）">
          <div className="meta-grid">
            <div className="meta-item"><span className="meta-label">通讯作者实名</span><span className="meta-value">{d.author.real_name}</span></div>
            <div className="meta-item"><span className="meta-label">机构</span><span className="meta-value">{d.author.institution}</span></div>
            <div className="meta-item"><span className="meta-label">联系邮箱（虚构）</span><span className="meta-value mono">{d.author.email || '—'}</span></div>
            <div className="meta-item"><span className="meta-label">作者账号 ID</span><span className="meta-value">{d.author.user_id}</span></div>
          </div>
          <hr className="divider" />
          <h4 className="small" style={{ marginBottom: 6 }}>作者申报回避表（{d.recusals.length}）</h4>
          {d.recusals.length === 0 ? <Empty text="无回避条目" /> : d.recusals.map((r: any) => (
            <div key={r.id} className="point">
              <span className="point-code" style={{ background: 'var(--red-soft)', color: 'var(--red)' }}>避</span>
              <span className="point-content"><strong>{r.name}</strong>（{r.institution}）：{r.reason}</span>
            </div>
          ))}
          <details className="mt-12"><summary className="small" style={{ cursor: 'pointer', color: 'var(--brand)' }}>责任编辑变更记录</summary>
            <div className="timeline mt-8">
              {d.assignment_logs.map((l: any) => (
                <div key={l.id} className="tl-item"><div className="tl-time">{l.at.replace('T', ' ')} · {l.action === 'reassigned' ? '换人' : '分派'} · {l.editor_name}</div>
                  <div className="tl-detail">{l.note}</div></div>
              ))}
            </div>
          </details>
        </Card>

        <Card title="匿名材料检查（开轮前置门）">
          {inInitialGate ? (
            <>
              <Banner kind={d.status === 'anonymity_fix' ? 'warn' : 'info'}>
                当前状态：{d.status_label}。请先运行服务端匿名扫描（匹配账号表实名/机构/邮箱/电话/身份栏目），确认干净后才能通过并启动第 1 轮；发现残留应退回作者匿名补正。
              </Banner>
              <div className="action-bar">
                <Button variant="secondary" onClick={scan}>运行匿名扫描</Button>
                <Button variant="danger" disabled={busy} onClick={() => run(() => post(`/editor/manuscripts/${d.id}/anonymity-review`, { decision: 'return', comment: comment || '匿名材料存在身份夹带，请补正' }), '已退回作者匿名补正')}>退回补正</Button>
                <Button variant="success" disabled={busy} onClick={() => run(() => post(`/editor/manuscripts/${d.id}/anonymity-review`, { decision: 'pass', comment }), '匿名检查通过，第 1 轮已启动并锁定 V1')}>检查通过 · 启动第1轮</Button>
              </div>
              <label className="field mt-12"><span className="field-label">检查意见（记入事件）</span>
                <input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="如：正文末尾残留作者信息段" /></label>
              {findings !== null && (
                findings.length === 0
                  ? <Banner kind="success">扫描未发现身份夹带。</Banner>
                  : <div className="confidential-box"><div className="cb-title">检出 {findings.length} 处疑似身份夹带</div>
                    <table className="data"><tbody>{findings.map((f: any, i: number) => (
                      <tr key={i}><td><StatusPill label={f.kind} color="red" /></td><td className="mono">{f.match}</td><td className="muted small">{f.snippet}</td></tr>
                    ))}</tbody></table>
                  </div>
              )}
            </>
          ) : gateRound ? (
            <>
              <Banner kind="warn">第 {gateRound.seq} 轮新稿（{gateRound.version?.label}）尚待匿名检查，通过后才能邀请审稿人。</Banner>
              <div className="action-bar">
                <Button variant="success" disabled={busy} onClick={() => run(() => post(`/editor/rounds/${gateRound.id}/anonymity-review`, { decision: 'pass', comment: '新稿匿名合格' }), `第 ${gateRound.seq} 轮匿名检查通过`)}>通过并开放邀稿</Button>
                <Button variant="danger" disabled={busy} onClick={() => run(() => post(`/editor/rounds/${gateRound.id}/anonymity-review`, { decision: 'return', comment: '新稿仍有身份残留' }), '已退回作者补正')}>退回补正</Button>
              </div>
            </>
          ) : (
            <Banner kind="success">首轮匿名稿已检查通过并锁定为 {d.rounds[0]?.version?.label}；后续轮次在“候选/报告”标签处理。</Banner>
          )}
        </Card>

        <Card title="当前匿名正文">
          <DocText text={d.content} compact />
        </Card>
      </div>
      <div>
        <Card title="图表清单"><FigureList figures={d.figures} compact /></Card>
        <Card title="不可变版本">
          {d.versions.map((v: any) => (
            <div key={v.id} className="point">
              <span className="point-code" style={{ background: 'var(--green-soft)', color: 'var(--green)' }}>V{v.version_no}</span>
              <span className="point-content"><strong>{v.label}</strong><br /><span className="muted small">{v.created_at.replace('T', ' ')} · {v.change_summary}</span></span>
            </div>
          ))}
        </Card>
      </div>
    </div>
  )
}

/* ---------------- 候选与邀约 ---------------- */
function CandidatesTab({ d, round, roundId, setRoundId, run, busy, askReason }: {
  d: any; round: any; roundId: number | null; setRoundId: (id: number) => void; run: any; busy: boolean
  askReason: (title: string, cb: (r: string) => Promise<void>) => void
}) {
  const cands = useAsync<{ candidates: any[] }>(() => get(`/editor/manuscripts/${d.id}/candidates`), [d.id])
  const [deadlineDays, setDeadlineDays] = useState(5)

  if (d.rounds.length === 0) return <Card><Empty text="尚未创建评审轮：请先在“匿名检查与稿件”中通过匿名检查。" /></Card>
  const assignedMap = new Map<number, any>((round?.assignments || []).map((a: any) => [a.reviewer_id, a]))

  const invite = (reviewerId: number) => run(
    () => post(`/editor/rounds/${roundId}/invitations`, { reviewer_id: reviewerId, deadline_days: deadlineDays }),
    '邀请已发送（待回复）'
  )

  return (
    <div>
      <Card title="选择评审轮">
        <div className="cal-controls">
          <select value={roundId ?? ''} onChange={(e) => setRoundId(Number(e.target.value))} style={{ width: 260 }}>
            {d.rounds.map((r: any) => <option key={r.id} value={r.id}>第 {r.seq} 轮（{r.status_label} · 席位 {r.seat_filled}/2 · 有效报告 {r.formal_report_count}）</option>)}
          </select>
          <label className="small muted">回复时限（模拟天）</label>
          <input type="number" min={1} max={30} value={deadlineDays} onChange={(e) => setDeadlineDays(Number(e.target.value))} style={{ width: 90 }} />
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => post(`/editor/rounds/${roundId}/sweep-timeouts`, {}), '超时清扫完成')}>立即清扫超时邀约</Button>
        </div>
        {round && !round.anonymity_passed && <Banner kind="warn" >该轮匿名检查尚未通过，邀请接口会被服务端拒绝。</Banner>}
      </Card>

      <Card title="候选审稿人核准（专业资格 + 作者回避表）">
        {cands.loading ? <Loading /> : (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>审稿人</th><th>机构 / 职称</th><th>专业方向</th><th>资格</th><th>回避</th><th>本轮状态</th><th>操作</th></tr></thead>
              <tbody>
                {(cands.data?.candidates || []).map((c) => {
                  const u = c.reviewer
                  const a = assignedMap.get(u.id)
                  return (
                    <tr key={u.id}>
                      <td><strong>{u.display_name}</strong><div className="small muted mono">{u.username}</div></td>
                      <td>{u.institution}<div className="small muted">{u.title}</div></td>
                      <td className="small">{(u.expertise || []).join('、')}</td>
                      <td>{c.qualified ? <StatusPill label="资格匹配" color="green" /> : <StatusPill label="方向待核" color="orange" />}
                        {c.matched_directions?.length > 0 && <div className="small muted">命中：{c.matched_directions.join('、')}</div>}</td>
                      <td>{c.recused ? <StatusPill label="命中回避" color="red" /> : <StatusPill label="无冲突" color="gray" />}
                        {c.recusal_reason && <div className="small" style={{ color: 'var(--red)' }}>{c.recusal_reason}</div>}</td>
                      <td>{a ? <StatusPill label={a.status_label} color={ASG_STATUS_COLOR[a.status]} /> : <span className="muted small">未邀请</span>}</td>
                      <td>
                        <div className="table-actions">
                          {c.recused ? <Button size="sm" disabled>回避禁邀</Button>
                            : a?.status === 'pending' ? <Button size="sm" variant="secondary" disabled>待回复</Button>
                            : a && ['accepted', 'submitted'].includes(a.status) ? <Button size="sm" variant="secondary" disabled>已是正式任务</Button>
                            : <Button size="sm" variant="primary" disabled={busy || !round?.anonymity_passed} onClick={() => invite(u.id)}>
                              {a ? '重新邀请' : '发邀请'}</Button>}
                          {a?.status === 'pending' && (
                            <Button size="sm" variant="danger" disabled={busy} onClick={() => askReason('撤回待回复邀约', (r) =>
                              run(() => post(`/editor/assignments/${a.id}/withdraw`, { reason: r }), '邀约已撤回'))}>撤回</Button>
                          )}
                          {a?.status === 'submitted' && (
                            <Button size="sm" variant="danger" disabled={busy} onClick={() => askReason('标记已交报告失效并释放席位', (r) =>
                              run(() => post(`/editor/assignments/${a.id}/invalidate`, { reason: r }), '任务/报告已失效，席位释放'))}>报告失效</Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="本轮邀约 / 席位明细（每轮正式任务至多 2 份）">
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>席</th><th>审稿人</th><th>状态</th><th>邀请时间</th><th>回复截止</th><th>处理记录</th></tr></thead>
            <tbody>
              {(round?.assignments || []).map((a: any) => (
                <tr key={a.id}>
                  <td>{a.slot_no ? `第 ${a.slot_no} 席` : '—'}</td>
                  <td><strong>{a.reviewer?.display_name}</strong><div className="small muted">{a.reviewer?.institution}</div></td>
                  <td><StatusPill label={a.status_label} color={ASG_STATUS_COLOR[a.status]} /></td>
                  <td className="small">{a.invited_at.replace('T', ' ')}</td>
                  <td className="small">{a.deadline_at.replace('T', ' ')}</td>
                  <td className="small muted">{a.reason || a.withdraw_by || '—'}</td>
                </tr>
              ))}
              {(!round?.assignments || round.assignments.length === 0) && <tr><td colSpan={6}><Empty text="尚未发出邀请" /></td></tr>}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

/* ---------------- 报告审看与发放 ---------------- */
function ReportsTab({ round, run, busy }: { round: any; run: any; busy: boolean }) {
  const [notes, setNotes] = useState<Record<number, string>>({})
  if (!round) return <Card><Empty text="请先选择评审轮。" /></Card>
  if (!round.reports.length) return <Card><Empty text="本轮还没有审稿报告。审稿人提交后，原件不可覆写，将出现在这里供审看。" /></Card>
  return (
    <div>
      <Banner kind="info">每份报告包含<strong>给编辑的保密栏</strong>（保密意见、审稿人个人倾向、编辑备注）与<strong>可发作者栏</strong>（公开摘要与逐条意见）。审看后点击“单独开放给作者”，作者只能看到可发栏；开放是逐份进行的，不等待第二份。</Banner>
      {round.reports.map((r: any) => (
        <Card key={r.id} title={`报告 #${r.id} · ${r.reviewer_name}（${r.reviewer_institution}） · 引用版本 #${r.version_id}`}
          extra={<span className="pill-row">
            {r.formal ? <StatusPill label="有效正式报告" color="green" /> : <StatusPill label={r.kind === 'late' ? '退出后晚交·非正规' : '已失效·非正规'} color="orange" />}
            <StatusPill label={r.release_state === 'released' ? `已开放 ${r.released_at?.replace('T', ' ')}` : '待审看开放'} color={r.release_state === 'released' ? 'blue' : 'orange'} />
          </span>}>
          {!r.formal && <Banner kind="warn">{r.late_attribution || r.invalidated_reason || '该报告不计入本轮两份有效报告。'}</Banner>}
          <div className="grid-2">
            <div className="confidential-box">
              <div className="cb-title">🔒 保密栏 · 仅责任编辑 / 主编可见（作者任何接口均不可见）</div>
              <div className="small"><strong>审稿人个人倾向：</strong>{r.reviewer_recommendation ? (DECISION_LABELS[r.reviewer_recommendation] || REC_LABEL[r.reviewer_recommendation] || r.reviewer_recommendation) : '未填写'}</div>
              <p style={{ whiteSpace: 'pre-wrap', margin: '8px 0' }}>{r.confidential_note || '（无保密意见）'}</p>
              {r.editor_review_note && <div className="small"><strong>编辑审看备注：</strong>{r.editor_review_note}</div>}
              {r.formal && r.release_state !== 'released' && (
                <>
                  <textarea rows={2} placeholder="编辑审看备注（保密，可选）" value={notes[r.id] || ''}
                    onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} />
                  <div className="action-bar">
                    <Button size="sm" variant="success" disabled={busy}
                      onClick={() => run(() => post(`/editor/reports/${r.id}/release`, { editor_note: notes[r.id] || '' }), '报告已审看并单独开放给作者')}>
                      审看通过 · 单独开放给作者
                    </Button>
                  </div>
                </>
              )}
            </div>
            <div className="public-box">
              <div className="pb-title">可发作者栏 · 开放后作者可见</div>
              <p style={{ whiteSpace: 'pre-wrap', margin: '0 0 8px' }}>{r.public_summary}</p>
              {r.points.map((p: any) => (
                <div className="point" key={p.id}><span className="point-code">{p.code}</span><span className="point-content">{p.content}</span></div>
              ))}
              {r.supplements?.map((s: any) => (
                <div key={s.id} style={{ marginTop: 10, borderTop: '1px dashed #cdd9ea', paddingTop: 8 }}>
                  <div className="small"><strong>补充意见 #{s.id}</strong>
                    <StatusPill label={s.release_state === 'released' ? '已开放' : '待开放'} color={s.release_state === 'released' ? 'blue' : 'orange'} /></div>
                  <p className="small" style={{ whiteSpace: 'pre-wrap' }}>公开：{s.public_text || '（无）'}</p>
                  {s.confidential_note && <p className="small" style={{ color: 'var(--red)' }}>保密：{s.confidential_note}</p>}
                  {s.release_state !== 'released' && r.formal && (
                    <Button size="sm" variant="success" disabled={busy}
                      onClick={() => run(() => post(`/editor/supplements/${s.id}/release`, {}), '补充意见已开放')}>开放补充意见</Button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </Card>
      ))}
    </div>
  )
}

/* ---------------- 建议与决定跟踪 ---------------- */
function RecommendTab({ d, round, run, busy }: { d: any; round: any; run: any; busy: boolean }) {
  const [rec, setRec] = useState(round?.recommendation?.recommendation || 'revise')
  const [rationale, setRationale] = useState(round?.recommendation?.rationale || '')
  useEffect(() => { setRec(round?.recommendation?.recommendation || 'revise'); setRationale(round?.recommendation?.rationale || '') }, [round?.id]) // eslint-disable-line
  if (!round) return <Card><Empty text="请先选择评审轮。" /></Card>
  const ready = round.formal_report_count >= 2

  return (
    <div>
      <Card title={`第 ${round.seq} 轮 · 两份有效报告齐备检查`}
        extra={<StatusPill label={`有效报告 ${round.formal_report_count}/2`} color={ready ? 'green' : 'orange'} />}>
        {!ready && <Banner kind="warn">须在本轮两份有效报告齐备后才能提出接收 / 返修 / 拒稿建议。当前 {round.formal_report_count} 份；迟到、失效报告不计入。</Banner>}
        <Banner kind="info">编辑建议仅供主编确认；系统不按意见票数自动发表。主编确认并签发后决定才对作者生效。</Banner>
        <div className="radio-row">
          {[['accept', '建议接收'], ['revise', '建议返修'], ['reject', '建议拒稿']].map(([v, label]) => (
            <button key={v} type="button" className={`radio-chip ${rec === v ? 'sel-changed' : ''}`}
              style={rec === v ? { background: 'var(--brand-soft)', borderColor: 'var(--brand)', color: 'var(--brand)' } : undefined}
              onClick={() => setRec(v)}>{label}</button>
          ))}
        </div>
        <label className="field"><span className="field-label">建议理由（含分歧处理说明，供主编决策）</span>
          <textarea rows={5} value={rationale} onChange={(e) => setRationale(e.target.value)}
            placeholder="如：两份报告在图1/图2合并上分歧……建议返修，由主编裁决图表归属" /></label>
        <div className="action-bar">
          <Button variant="primary" disabled={busy || !ready}
            onClick={() => run(() => post(`/editor/rounds/${round.id}/recommendation`, { recommendation: rec, rationale }), '建议已提交，等待主编确认签发')}>
            提交处理建议
          </Button>
        </div>
        {round.recommendation && <Banner kind="success">最近建议：{({ accept: '接收', revise: '返修', reject: '拒稿' } as any)[round.recommendation.recommendation]}（{round.recommendation.editor_name}，{round.recommendation.updated_at?.replace('T', ' ')}）</Banner>}
      </Card>

      {round.decision && (
        <Card title="主编已签发决定（只读跟踪）" extra={<StatusPill label={DECISION_LABELS[round.decision.decision] || round.decision.decision} color="green" />}>
          <div className="small muted">主编：{round.decision.chief_name} · {round.decision.issued_at.replace('T', ' ')}</div>
          <hr className="divider" />
          <DocText text={round.decision.letter} compact />
          {round.decision.requirements?.length > 0 && (
            <ol style={{ lineHeight: 2 }}>{round.decision.requirements.map((r: any) => <li key={r.id}>{r.content}</li>)}</ol>
          )}
        </Card>
      )}
    </div>
  )
}
