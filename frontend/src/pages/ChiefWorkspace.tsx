import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { get, post, errText, DECISION_LABELS, recommendLabel } from '../api'
import { Banner, Button, Card, Empty, Loading, StatusPill, useAsync } from '../components/ui'
import { DocText, FigureList } from '../components/Figures'
import { ApprovedVsProposed } from '../components/Authorship'

const DECISION_OPTIONS = [
  { v: 'accept', label: '接收', color: 'sel-changed' },
  { v: 'minor_revise', label: '小修后接收', color: 'sel-not' },
  { v: 'major_revise', label: '大修后再审', color: 'sel-not' },
  { v: 'reject', label: '拒稿', color: 'sel-draft' },
]

const SAMPLE_LETTER = `林知远老师：

您的稿件已经完成本轮双匿名评审。两份报告在“图1与图2是否合并”上存在分歧：审稿人A建议合并以节省版面；审稿人B指出两图分别承担概念框架与数据流程职能，主张保留作对照。

主编经审看两份报告、保密意见与责任编辑的分歧说明，决定：保留图1与图2作“概念框架—数据流程”对照，不采纳合并建议。理由是两图抽象层级不同，合并将模糊论证分工；可通过正文交叉引用强化联系。作者第3日准备稿中的合并试改属于未定方向的提前试改，正式返修须回退该改动或说明保留理由。

请按决定信所列最终要求与两份报告的全部条目逐条回应（标记已改位置或说明未采纳理由），形成新稿后开启新一轮评审。

《图情学报》主编 周明衡`

export default function ChiefWorkspace() {
  const { id } = useParams()
  const mid = Number(id)
  const nav = useNavigate()
  const m = useAsync<any>(() => get(`/chief/manuscripts/${mid}`), [mid])
  const editors = useAsync<{ editors: any[] }>(() => get('/chief/editors'), [])
  const [roundId, setRoundId] = useState<number | null>(null)
  const [editorId, setEditorId] = useState<number | null>(null)
  const [notice, setNotice] = useState<{ kind: string; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const [decision, setDecision] = useState('minor_revise')
  const [letter, setLetter] = useState('')
  const [reqs, setReqs] = useState<string[]>([''])

  useEffect(() => {
    if (m.data && roundId === null && m.data.rounds.length) setRoundId(m.data.rounds[m.data.rounds.length - 1].id)
    if (m.data && editorId === null) setEditorId(m.data.responsible_editor?.id ?? null)
  }, [m.data, roundId, editorId])

  const run = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true); setNotice(null)
    try { await fn(); setNotice({ kind: 'success', text: ok }); await m.reload() }
    catch (e) { setNotice({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  if (m.loading || !m.data) return <Loading />
  const d = m.data
  const round = d.rounds.find((r: any) => r.id === roundId) || d.rounds[d.rounds.length - 1] || null

  const assignEditor = () => run(
    () => post(`/chief/manuscripts/${mid}/assign-editor`, { editor_id: editorId }),
    '责任编辑已变更；原编辑对该稿的编辑权限即时回收'
  )

  const issue = () => {
    const requirements = reqs.map((x) => x.trim()).filter(Boolean)
    if (!letter.trim()) { setNotice({ kind: 'error', text: '请填写决定信正文' }); return }
    run(() => post(`/chief/rounds/${round.id}/decision`, { decision, letter, requirements }),
      `决定已签发：${DECISION_LABELS[decision]}，作者已可在“决定信/正式返修”中查看`)
  }

  return (
    <div>
      <div className="crumb"><a href="#/chief" onClick={(e) => { e.preventDefault(); nav('/chief') }}>← 主编工作台</a> / {d.code}</div>
      <div className="page-head">
        <h1 style={{ fontSize: 20 }}>{d.title}</h1>
        <p className="mono">{d.code} · {d.direction} · 作者 {d.author.real_name}（{d.author.institution}） · 状态 {d.status_label}</p>
      </div>
      {notice && <Banner kind={notice.kind === 'success' ? 'success' : 'error'}>{notice.text}</Banner>}

      <Card title="责任编辑分派 / 换人（换人后旧编辑权限回收）">
        <div className="cal-controls">
          <select style={{ width: 300 }} value={editorId ?? ''} onChange={(e) => setEditorId(Number(e.target.value))}>
            {editors.data?.editors.map((e) => <option key={e.id} value={e.id}>{e.display_name}（{e.institution}）{e.is_active ? '' : '·已停用'}</option>)}
          </select>
          <Button variant="secondary" disabled={busy || !editorId} onClick={assignEditor}>变更责任编辑</Button>
          <span className="small muted">当前：{d.responsible_editor?.display_name || '未分派'}</span>
        </div>
        <details className="mt-12"><summary className="small" style={{ cursor: 'pointer', color: 'var(--brand)' }}>分派记录</summary>
          <div className="timeline mt-8">{d.assignment_logs.map((l: any) => (
            <div key={l.id} className="tl-item"><div className="tl-time">{l.at.replace('T', ' ')} · {l.action === 'reassigned' ? '换人' : '分派'} · {l.editor_name}</div><div className="tl-detail">{l.note}</div></div>
          ))}</div>
        </details>
      </Card>

      <Card title="选择评审轮">
        <div className="cal-controls">
          <select style={{ width: 320 }} value={roundId ?? ''} onChange={(e) => setRoundId(Number(e.target.value))}>
            {d.rounds.map((r: any) => <option key={r.id} value={r.id}>第 {r.seq} 轮 · {r.status_label} · 有效报告 {r.formal_report_count}/2</option>)}
          </select>
        </div>
      </Card>

      {d.authorship && (
        <Card title="主编可见：署名变更概览（只读）">
          <Banner kind="info">署名变更由责任编辑按成包协议办理：编辑核查贡献与证明资料、确认包全员同意后批准生效；主编在此核对“已批准名单”与“申请中名单”，不把申请中的名单当作已批准。署名批准不等于内容通过。</Banner>
          {d.authorship.open_package && (
            <Banner kind="warn">正在办理的确认包 #{d.authorship.open_package.seq}：{d.authorship.open_package.status_label}；确认范围 {d.authorship.open_package.signature_scope_count} 人，尚未生效。</Banner>
          )}
        </Card>
      )}
      <ApprovedVsProposed authorship={d.authorship} />

      {!round ? <Card><Empty text="该稿尚无评审轮。" /></Card> : (
        <>
          <Card title={`第 ${round.seq} 轮 · 报告全文（含保密栏，主编可见）`}
            extra={<StatusPill label={`有效报告 ${round.formal_report_count}/2`} color={round.formal_report_count >= 2 ? 'green' : 'orange'} />}>
            {round.reports.length === 0 && <Empty text="本轮暂无报告。" />}
            {round.reports.map((r: any) => (
              <div key={r.id} className="opinion">
                <div className="opinion-head">
                  <span className="alias">{r.reviewer_name}</span>
                  <span className="small muted">{r.reviewer_institution} · 报告#{r.id} · 引用版本#{r.version_id}</span>
                  {r.formal ? <StatusPill label="正式" color="green" /> : <StatusPill label="非正规" color="orange" />}
                  <StatusPill label={r.release_state === 'released' ? '已逐份开放作者' : '未开放'} color={r.release_state === 'released' ? 'blue' : 'gray'} />
                </div>
                <div className="opinion-body">
                  {!r.formal && <Banner kind="warn">{r.late_attribution || r.invalidated_reason}</Banner>}
                  <div className="grid-2">
                    <div className="confidential-box">
                      <div className="cb-title">🔒 保密栏</div>
                      <div className="small"><strong>审稿人倾向：</strong>{r.reviewer_recommendation || '未填'}</div>
                      <p style={{ whiteSpace: 'pre-wrap' }}>{r.confidential_note || '（无）'}</p>
                      {r.editor_review_note && <p className="small"><strong>编辑备注：</strong>{r.editor_review_note}</p>}
                    </div>
                    <div className="public-box">
                      <div className="pb-title">可发作者栏（原意保留）</div>
                      <p style={{ whiteSpace: 'pre-wrap' }}>{r.public_summary}</p>
                      {r.points.map((p: any) => <div className="point" key={p.id}><span className="point-code">{p.code}</span><span className="point-content">{p.content}</span></div>)}
                      {r.supplements.map((s: any) => (
                        <div key={s.id} className="small mt-8"><strong>补充：</strong>{s.public_text}
                          {s.confidential_note && <span style={{ color: 'var(--red)' }}>｜保密：{s.confidential_note}</span>}</div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </Card>

          <Card title="责任编辑建议">
            {round.recommendation ? (
              <Banner kind={round.recommendation.recommendation === 'reject' ? 'error' : 'info'}>
                编辑 {round.recommendation.editor_name} 建议：
                <strong>{recommendLabel(round.recommendation.recommendation)}</strong>
                （{round.recommendation.updated_at?.replace('T', ' ')}）<br />
                <span style={{ whiteSpace: 'pre-wrap' }}>{round.recommendation.rationale}</span>
              </Banner>
            ) : <Banner kind="warn">责任编辑尚未提交建议（须两份有效报告齐备）。主编不能越过该流程直接签发。</Banner>}
          </Card>

          {round.decision ? (
            <Card title="已签发决定">
              <StatusPill label={DECISION_LABELS[round.decision.decision]} color="green" />
              <div className="small muted mt-8">签发时间 {round.decision.issued_at.replace('T', ' ')}</div>
              <hr className="divider" />
              <DocText text={round.decision.letter} compact />
              <ol style={{ lineHeight: 2 }}>{round.decision.requirements?.map((r: any) => <li key={r.id}>{r.content}</li>)}</ol>
            </Card>
          ) : (
            <Card title="主编确认并签发正式决定（不按票数自动判发表）">
              {round.formal_report_count < 2 && <Banner kind="error">两份有效报告不齐，不能签发。</Banner>}
              {!round.recommendation && <Banner kind="error">责任编辑建议缺失，不能签发。</Banner>}
              <div className="radio-row">
                {DECISION_OPTIONS.map((o) => (
                  <button key={o.v} type="button" className={`radio-chip ${decision === o.v ? o.color : ''}`}
                    onClick={() => setDecision(o.v)}>{o.label}</button>
                ))}
              </div>
              <label className="field"><span className="field-label">决定信（对作者公开）</span>
                <textarea rows={10} value={letter} onChange={(e) => setLetter(e.target.value)} placeholder="撰写决定信：综合两份报告与编辑分歧说明，明确裁决……" />
                <Button size="sm" variant="ghost" onClick={() => setLetter(SAMPLE_LETTER)}>填入样例决定信（图1/图2分歧裁决）</Button>
              </label>
              <div className="field">
                <span className="field-label">主编最终要求（返修时作者须逐条回应；留空则无附加要求）</span>
                {reqs.map((r, i) => (
                  <div key={i} style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
                    <input value={r} placeholder={`要求 ${i + 1}，如：保留图1图2并补充交叉引用`}
                      onChange={(e) => setReqs(reqs.map((x, j) => (j === i ? e.target.value : x)))} />
                    <Button size="sm" variant="ghost" onClick={() => setReqs(reqs.filter((_, j) => j !== i))}>删</Button>
                  </div>
                ))}
                <Button size="sm" variant="secondary" onClick={() => setReqs([...reqs, ''])}>＋ 增加要求</Button>
              </div>
              <div className="action-bar">
                <Button variant="success" disabled={busy || round.formal_report_count < 2 || !round.recommendation} onClick={issue}>
                  确认签发决定（作者即刻可见）
                </Button>
              </div>
            </Card>
          )}

          <Card title="本轮绑定的匿名稿与图表（主编可查）">
            <DocText text={round.version?.content || ''} compact />
            <hr className="divider" />
            <FigureList figures={round.version?.figures || []} compact />
          </Card>
        </>
      )}
    </div>
  )
}
