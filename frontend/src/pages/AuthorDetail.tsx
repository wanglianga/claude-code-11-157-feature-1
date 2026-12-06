import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { get, post, put, errText, MS_STATUS_COLOR, DECISION_COLOR } from '../api'
import { Banner, Button, Card, Empty, Loading, StatusPill, Tabs, useAsync } from '../components/ui'
import { DocText, FigureList } from '../components/Figures'
import { ApprovedVsProposed, AuthorChangeForm, MySignaturePanel } from '../components/Authorship'

type TabKey = 'progress' | 'opinions' | 'prep' | 'revision' | 'decision' | 'authorship'

export default function AuthorDetail() {
  const { id } = useParams()
  const mid = Number(id)
  const nav = useNavigate()
  const [tab, setTab] = useState<TabKey>('progress')
  const m = useAsync<any>(() => get(`/author/manuscripts/${mid}`), [mid])
  const ev = useAsync<{ events: any[] }>(() => get(`/demo/events?manuscript_id=${mid}`), [mid])

  if (m.loading || !m.data) return <Loading />
  const d = m.data
  const opinionCount = d.rounds.flatMap((r: any) => r.reports).length
  const reqCount = d.revision_package?.requirements?.length ?? 0

  return (
    <div>
      <div className="crumb"><a href="#/author" onClick={(e) => { e.preventDefault(); nav('/author') }}>← 我的投稿</a> / {d.code}</div>
      <div className="page-head">
        <div className="flex-between">
          <div>
            <h1 style={{ fontSize: 21 }}>{d.title}</h1>
            <p className="mono">{d.code} · 研究方向：{d.direction} · 提交于 {d.created_at.replace('T', ' ')}</p>
          </div>
          <StatusPill label={d.status_label} color={MS_STATUS_COLOR[d.status]} />
        </div>
      </div>

      {d.status === 'withdrawn' && <Banner kind="warn">该稿件已撤稿：不再接收新的正式意见；撤稿前已开放的意见仍保留可读，未完邀约与任务已关闭。</Banner>}
      {m.error && <Banner kind="error">{m.error}</Banner>}

      <Tabs active={tab} onChange={(k) => setTab(k as TabKey)} tabs={[
        { key: 'progress', label: '进度与时间线' },
        { key: 'opinions', label: '开放意见', count: opinionCount },
        { key: 'prep', label: '准备稿（试改）', count: d.prep_drafts.length },
        { key: 'revision', label: '正式返修', count: reqCount || undefined },
        { key: 'decision', label: '决定信', count: d.decisions.length },
        { key: 'authorship', label: '署名变更', count: (d.my_signatures?.length || d.authorship?.open_package ? 1 : undefined) },
      ]} />

      {tab === 'progress' && <ProgressTab d={d} events={ev.data?.events || []} />}
      {tab === 'opinions' && <OpinionsTab d={d} />}
      {tab === 'prep' && <PrepTab d={d} onChanged={m.reload} />}
      {tab === 'revision' && <RevisionTab d={d} mid={mid} onChanged={m.reload} />}
      {tab === 'decision' && <DecisionTab d={d} />}
      {tab === 'authorship' && <AuthorshipTab d={d} mid={mid} onChanged={m.reload} />}
    </div>
  )
}

/* ---------------- 进度 ---------------- */
function ProgressTab({ d, events }: { d: any; events: any[] }) {
  return (
    <div className="grid-main-side">
      <div>
        <Card title="稿件信息（作者视角）">
          <div className="meta-grid">
            <div className="meta-item"><span className="meta-label">稿件编号</span><span className="meta-value mono">{d.code}</span></div>
            <div className="meta-item"><span className="meta-label">研究方向</span><span className="meta-value">{d.direction}</span></div>
            <div className="meta-item"><span className="meta-label">当前状态</span><span className="meta-value"><StatusPill label={d.status_label} color={MS_STATUS_COLOR[d.status]} /></span></div>
            <div className="meta-item"><span className="meta-label">最近更新</span><span className="meta-value">{d.updated_at.replace('T', ' ')}</span></div>
          </div>
          {d.withdraw_reason && <Banner kind="warn" >撤稿原因：{d.withdraw_reason}</Banner>}
          <hr className="divider" />
          <h4 className="small" style={{ marginBottom: 8 }}>评审轮次</h4>
          {d.rounds.map((r: any) => (
            <div key={r.id} className="opinion" style={{ marginBottom: 10 }}>
              <div className="opinion-head">
                <span className="alias">第 {r.seq} 轮</span>
                <StatusPill label={r.status_label} color={r.status === 'decided' ? 'green' : r.status.includes('withdrawn') ? 'gray' : 'blue'} />
                <span className="small muted">绑定：{r.version_label}</span>
                <span className="small muted">已开放报告 {r.reports.length} 份</span>
              </div>
            </div>
          ))}
        </Card>
        <Card title="操作时间线（按作者视角脱敏）">
          <div className="timeline">
            {events.length === 0 && <Empty text="暂无事件" />}
            {events.map((e) => (
              <div key={e.id} className={`tl-item ${['decision', 'withdraw', 'report_release'].includes(e.type) ? 'tl-key' : ''}`}>
                <div className="tl-time">第 {e.day_index} 日 · {e.at.replace('T', ' ')}{e.actor_name ? ` · ${e.actor_name}` : ''}</div>
                <div className="tl-title">{e.title}</div>
                {e.detail && <div className="tl-detail">{e.detail}</div>}
              </div>
            ))}
          </div>
        </Card>
      </div>
      <div className="sticky-side">
        <Card title="发放协议说明">
          <p className="small" style={{ margin: 0 }}>{d.release_protocol_text}</p>
          <hr className="divider" />
          <p className="small muted mb-0">提示：准备稿与逐点回复草稿可随时保存；只有主编发出返修决定后，“正式返修”页才开放提交，且所有必答项补齐、已改项填写位置后方可提交。</p>
        </Card>
        <Card title="正文与图表清单（当前）">
          <DocText text={d.content} compact />
          <hr className="divider" />
          <FigureList figures={d.figures} compact />
        </Card>
      </div>
    </div>
  )
}

/* ---------------- 开放意见（逐份） ---------------- */
function OpinionsTab({ d }: { d: any }) {
  const roundsWithReports = d.rounds.filter((r: any) => r.reports.length > 0)
  if (!roundsWithReports.length) return <Card><Empty text="暂无经责任编辑审看并开放的评审意见。报告提交后需经编辑审看才会逐份开放。" /></Card>
  return (
    <div>
      <Banner kind="info">本平台采用<strong>逐份审看后单独开放</strong>协议：每份报告经编辑审看即开放，可见时间以时间线为准；先到的意见不代表更高效力，也不代表已作出返修决定。保密给编辑的意见与审稿人身份不会出现在本页。</Banner>
      {roundsWithReports.map((r: any) => (
        <Card key={r.id} title={`第 ${r.seq} 轮 · 已开放意见（${r.reports.length} 份） · 原稿 ${r.version_label}`}>
          {r.reports.map((rep: any) => (
            <div key={rep.id} className="opinion">
              <div className="opinion-head">
                <span className="alias">{rep.alias}</span>
                <Badge2 text={`开放于 ${rep.released_at.replace('T', ' ')}（模拟第${dayOf(rep.released_at)}日）`} />
                {!rep.formal && <StatusPill label="非本轮正式要求" color="orange" />}
              </div>
              <div className="opinion-body">
                {rep.notice && <Banner kind="warn">{rep.notice}</Banner>}
                <p className="opinion-summary">{rep.public_summary}</p>
                {rep.points.map((p: any) => (
                  <div className="point" key={p.id}>
                    <span className="point-code">{p.code}</span>
                    <span className="point-content">{p.content}</span>
                  </div>
                ))}
                {rep.supplements?.length > 0 && (
                  <>
                    <hr className="divider" />
                    <h4 className="small" style={{ marginBottom: 6 }}>补充意见（另留记录，经审看开放）</h4>
                    {rep.supplements.map((s: any) => (
                      <div key={s.id} className="point">
                        <span className="point-code">补</span>
                        <span className="point-content">{s.public_text}<span className="tl-time">（{s.released_at?.replace('T', ' ')} 开放）</span></span>
                      </div>
                    ))}
                  </>
                )}
              </div>
            </div>
          ))}
        </Card>
      ))}
    </div>
  )
}

function Badge2({ text }: { text: string }) {
  return <span className="badge badge-blue">{text}</span>
}
function dayOf(iso: string) {
  const base = new Date('2026-03-02T09:00:00')
  const t = new Date(iso)
  return Math.floor((t.getTime() - base.getTime()) / 86400000) + 1
}

/* ---------------- 准备稿 ---------------- */
function PrepTab({ d, onChanged }: { d: any; onChanged: () => void }) {
  const drafts: any[] = d.prep_drafts || []
  const [selectedId, setSelectedId] = useState<number | null>(drafts[0]?.id ?? null)
  const [editingNew, setEditingNew] = useState(false)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: string; text: string } | null>(null)

  useEffect(() => {
    const cur = drafts.find((x) => x.id === selectedId)
    if (cur && !editingNew) { setTitle(cur.title); setBody(cur.body); setNote('') }
  }, [selectedId, d]) // eslint-disable-line

  const startNew = () => { setEditingNew(true); setSelectedId(null); setTitle('新准备稿'); setBody(''); setNote(''); setMsg(null) }
  const select = (id: number) => { setEditingNew(false); setSelectedId(id); setMsg(null) }

  const save = async () => {
    setBusy(true); setMsg(null)
    try {
      if (editingNew || selectedId === null) {
        const created = await post<any>(`/author/manuscripts/${d.id}/prep-drafts`, { title, body, note })
        setMsg({ kind: 'success', text: '准备稿已保存（含本次修改快照）。准备稿不会形成正式版本，也不能代替正式返修提交。' })
        await onChanged()
        setEditingNew(false); setSelectedId(created.id)
      } else {
        await put(`/author/prep-drafts/${selectedId}`, { title, body, note })
        setMsg({ kind: 'success', text: '已保存新版本快照，可在下方查看改动轨迹。' })
        onChanged()
      }
    } catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  const selected = drafts.find((x) => x.id === selectedId)

  return (
    <div className="grid-main-side">
      <Card title="准备稿编辑器（试改 / 整理答复）" extra={<Button size="sm" onClick={startNew}>＋ 新建准备稿</Button>}>
        <Banner kind="info">准备稿在任意意见开放后即可保存，用于提前整理答复与试改；它<strong>不是</strong>正式返修，不产生新稿或新评审轮，也不能提前提交。</Banner>
        {msg && <Banner kind={msg.kind === 'success' ? 'success' : 'error'}>{msg.text}</Banner>}
        <label className="field"><span className="field-label">标题</span><input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="field"><span className="field-label">试改内容 / 答复草稿</span>
          <textarea rows={12} value={body} onChange={(e) => setBody(e.target.value)} placeholder="例如：第3日试改——按审稿人A建议把图1、图2合并为组合图……（后续若主编裁决保留两图，正式返修须回退此改动或解释）" />
        </label>
        <label className="field"><span className="field-label">本次保存说明（记入快照）</span>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="如：第3日下午补充合并草图说明" />
        </label>
        <div className="action-bar">
          <Button disabled={busy} onClick={save}>{busy ? '保存中…' : '保存准备稿（留修改快照）'}</Button>
        </div>
      </Card>

      <div>
        <Card title={`我的准备稿（${drafts.length}）`}>
          {drafts.length === 0 && <Empty text="还没有准备稿。看到开放意见后可在这里试改。" />}
          <div className="item-list">
            {drafts.map((p) => (
              <div key={p.id} className={`item-card ${selectedId === p.id && !editingNew ? '' : ''}`}
                style={selectedId === p.id && !editingNew ? { borderColor: 'var(--brand)' } : undefined}
                onClick={() => select(p.id)}>
                <div className="ic-title" style={{ fontSize: 14.5 }}>{p.title}</div>
                <div className="ic-meta"><span>更新 {p.updated_at.replace('T', ' ')}</span><span>修改快照 {p.versions.length} 个</span></div>
              </div>
            ))}
          </div>
        </Card>
        {selected && (
          <Card title="修改轨迹（不可变快照）">
            <div className="timeline">
              {[...selected.versions].reverse().map((v: any) => (
                <div key={v.id} className="tl-item">
                  <div className="tl-time">{v.at.replace('T', ' ')}{v.note ? ` · ${v.note}` : ''}</div>
                  <details><summary className="small" style={{ cursor: 'pointer', color: 'var(--brand)' }}>查看该版内容</summary>
                    <div className="doc-text compact mt-8" style={{ maxHeight: 260 }}>{v.body}</div>
                  </details>
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}

/* ---------------- 正式返修 ---------------- */
function RevisionTab({ d, mid, onChanged }: { d: any; mid: number; onChanged: () => void }) {
  const pkg = d.revision_package
  const [responses, setResponses] = useState<Record<number, { reply: string; resolution: string; change_location: string }>>({})
  const [content, setContent] = useState(d.content || '')
  const [figures, setFigures] = useState<any[]>(d.figures || [])
  const [summary, setSummary] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: string; text: string } | null>(null)
  const [loadedPkg, setLoadedPkg] = useState<number | null>(null)

  useEffect(() => {
    if (!pkg || loadedPkg === pkg.id) return
    const init: any = {}
    for (const req of pkg.requirements) {
      init[req.requirement_id] = req.response
        ? { reply: req.response.reply || '', resolution: req.response.resolution || 'draft', change_location: req.response.change_location || '' }
        : { reply: '', resolution: 'draft', change_location: '' }
    }
    setResponses(init)
    setContent(d.content || '')
    setFigures(d.figures || [])
    setLoadedPkg(pkg.id)
    setMsg(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pkg?.id])

  if (!pkg) {
    return <Card><Empty text="当前没有可处理的正式返修包。主编签发“返修”决定后，本页将列出两份报告的全部条目与主编最终要求，供逐条回应。此前可在“准备稿”页提前试改。" /></Card>
  }

  const submitted = pkg.status === 'submitted'
  const setR = (rid: number, patch: Partial<{ reply: string; resolution: string; change_location: string }>) =>
    setResponses((s) => ({ ...s, [rid]: { ...s[rid], ...patch } }))

  const incomplete = pkg.requirements.filter((req: any) => {
    const r = responses[req.requirement_id]
    if (!r || !r.reply.trim()) return true
    if (r.resolution === 'changed' && !r.change_location.trim()) return true
    if (r.resolution === 'draft') return true
    return false
  })

  const saveDraft = async () => {
    setBusy(true); setMsg(null)
    try {
      await put(`/author/revision-packages/${pkg.id}/responses`, {
        responses: pkg.requirements.map((req: any) => ({ requirement_id: req.requirement_id, ...responses[req.requirement_id] })),
      })
      setMsg({ kind: 'success', text: '逐点回复草稿已保存（未补齐也可保存，但不能提交）。' })
      onChanged()
    } catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  const submit = async () => {
    setBusy(true); setMsg(null)
    try {
      await post(`/author/revision-packages/${pkg.id}/submit`, { content, figures, change_summary: summary })
      setMsg({ kind: 'success', text: '正式返修已提交：已生成不可变新稿与新一轮评审，旧轮报告仍引用原稿。' })
      onChanged()
    } catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  return (
    <div>
      {submitted ? (
        <Banner kind="success">
          返修包已于 {pkg.submitted_at?.replace('T', ' ')} 正式提交：新稿版本 #{pkg.new_version_id} 已绑定第 {d.rounds.length} 轮（新轮编号 #{pkg.new_round_id}），
          需经责任编辑匿名检查后启动评审。可在“进度与时间线”查看后续。
        </Banner>
      ) : (
        <Banner kind="warn">
          正式返修须逐条回应 <strong>{pkg.requirements.length}</strong> 个必答项（两份有效报告的全部公开意见 + 主编最终要求）：
          选择“已修改”必须填写正文位置；选择“未采纳”必须说明理由。当前本地未完成 <strong>{incomplete.length}</strong> 项。
          保存草稿不触发提交；提交时服务端会再次强制校验。
        </Banner>
      )}
      {msg && <Banner kind={msg.kind === 'success' ? 'success' : 'error'}>{msg.text}</Banner>}

      <Card title={`逐点回复（返修包 #${pkg.id}）`}>
        {pkg.requirements.map((req: any, idx: number) => {
          const r = responses[req.requirement_id] || { reply: '', resolution: 'draft', change_location: '' }
          const missing = incomplete.some((x: any) => x.requirement_id === req.requirement_id)
          return (
            <div key={req.requirement_id} className={`response-item ${missing && !submitted ? 'missing' : ''}`}>
              <div className="response-req">
                <span className="req-label">#{idx + 1} {req.label}</span>
                <span className="req-source">{req.source_type === 'chief' ? '主编最终要求' : `首轮意见 · 引用报告#${req.report_id}/意见#${req.point_id}`}</span>
                <div style={{ marginTop: 6 }}>{req.content}</div>
              </div>
              {submitted ? (
                <div>
                  <p className="small"><strong>处理：</strong>{r.resolution === 'changed' ? '已修改' : r.resolution === 'not_adopted' ? '未采纳' : '草稿'}
                    {r.change_location && <> · 位置：{r.change_location}</>}</p>
                  <div className="doc-text compact" style={{ maxHeight: 200 }}>{r.reply}</div>
                </div>
              ) : (
                <>
                  <div className="radio-row">
                    {[
                      { v: 'changed', label: '已按意见修改（填位置）', cls: 'sel-changed' },
                      { v: 'not_adopted', label: '未采纳（说明理由）', cls: 'sel-not' },
                      { v: 'draft', label: '暂存/未定', cls: 'sel-draft' },
                    ].map((o) => (
                      <button key={o.v} type="button"
                        className={`radio-chip ${r.resolution === o.v ? o.cls : ''}`}
                        onClick={() => setR(req.requirement_id, { resolution: o.v })}>{o.label}</button>
                    ))}
                  </div>
                  <textarea rows={3} placeholder="逐条回复：说明修改内容 / 未采纳理由（须回应主编最终要求与分歧裁决）"
                    value={r.reply} onChange={(e) => setR(req.requirement_id, { reply: e.target.value })} />
                  {r.resolution === 'changed' && (
                    <input className="mt-8" placeholder="已改位置，如：返修新稿 V2 第3.1节末 / 图1图注 / 表2"
                      value={r.change_location} onChange={(e) => setR(req.requirement_id, { change_location: e.target.value })} />
                  )}
                </>
              )}
            </div>
          )
        })}
        {!submitted && (
          <div className="action-bar">
            <Button variant="secondary" disabled={busy} onClick={saveDraft}>保存回复草稿</Button>
          </div>
        )}
      </Card>

      {!submitted && (
        <Card title="返修新稿正文与图表清单（将生成不可变新版本并绑定新评审轮）">
          <label className="field"><span className="field-label">新稿正文（须保持匿名；服务端会再次扫描身份夹带）</span>
            <textarea rows={14} value={content} onChange={(e) => setContent(e.target.value)} />
          </label>
          <div className="field">
            <span className="field-label">图表清单（可更新图注/新增表格）</span>
            <FigureList figures={figures} />
            <details className="mt-8">
              <summary className="small" style={{ cursor: 'pointer', color: 'var(--brand)' }}>编辑图表清单 JSON</summary>
              <textarea rows={6} className="mt-8" value={JSON.stringify(figures, null, 2)}
                onChange={(e) => { try { setFigures(JSON.parse(e.target.value)) } catch { /* 输入中 */ } }} />
            </details>
          </div>
          <label className="field"><span className="field-label">返修说明（变更摘要）</span>
            <input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="如：保留图1图2并补交叉引用、新增表2……" />
          </label>
          <div className="action-bar">
            <Button variant="secondary" disabled={busy} onClick={saveDraft}>先保存回复草稿</Button>
            <Button variant="success" disabled={busy} onClick={submit}>{busy ? '提交中…' : '正式提交返修（校验全部必答项）'}</Button>
          </div>
        </Card>
      )}
    </div>
  )
}

/* ---------------- 署名变更 ---------------- */
function AuthorshipTab({ d, mid, onChanged }: { d: any; mid: number; onChanged: () => void }) {
  return (
    <div>
      <MySignaturePanel mid={mid} mySignatures={d.my_signatures || []} onChanged={onChanged} />
      <ApprovedVsProposed authorship={d.authorship} />
      {d.can_initiate_change && <AuthorChangeForm mid={mid} onChanged={onChanged} />}
      {d.authorship?.handoffs?.length > 0 && (
        <Card title="返修草稿交接记录（通讯作者变更生效时）">
          {d.authorship.handoffs.map((h: any) => (
            <div key={h.id} className="opinion" style={{ marginBottom: 8 }}>
              <div className="opinion-body">
                <div className="small">
                  返修包 #{h.package_id}：{h.status_label} · 由 {h.from?.display_name || '—'} → {h.to?.display_name || '—'}
                  {h.handed_at && <> · 交接于 {h.handed_at.replace('T', ' ')}</>}
                </div>
                {h.memo && <div className="small muted">{h.memo}</div>}
                {h.status === 'draft' && h.to && <HandoffAcceptButton handoffId={h.id} onChanged={onChanged} />}
              </div>
            </div>
          ))}
        </Card>
      )}
      <AuthorshipRequestHistory authorship={d.authorship} />
    </div>
  )
}

function HandoffAcceptButton({ handoffId, onChanged }: { handoffId: number; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const accept = async () => {
    setBusy(true); setMsg('')
    try { await post(`/authorship/handoffs/${handoffId}/submit`, { memo: '已确认接管未提交返修草稿' }); setMsg('已接管'); onChanged() }
    catch (e) { setMsg(errText(e)) } finally { setBusy(false) }
  }
  return (
    <div className="action-bar">
      {msg && <span className="small">{msg}</span>}
      <Button size="sm" variant="secondary" disabled={busy} onClick={accept}>接管未提交返修草稿（原作者历史意见保留）</Button>
    </div>
  )
}

function AuthorshipRequestHistory({ authorship }: { authorship: any }) {
  const hist = authorship?.request_history || []
  if (!hist.length) return null
  return (
    <Card title="署名变更申请历史（含拒绝理由、来源与正式生效去向）">
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>#</th><th>类型</th><th>目标</th><th>来源</th><th>状态</th><th>拒绝/说明</th><th>生效去向</th></tr></thead>
          <tbody>
            {hist.map((r: any) => (
              <tr key={r.id}>
                <td>{r.id}</td>
                <td className="small">{r.kind_label}</td>
                <td className="small">{r.target_name || (r.order && r.order.join('，')) || '—'}</td>
                <td className="small">{r.requested_by?.display_name || '—'}</td>
                <td><StatusPill label={r.status_label} color={r.status === 'applied' ? 'green' : r.status === 'rejected' || r.status === 'withdrawn' ? 'red' : 'gray'} /></td>
                <td className="small muted">{r.decision_reason || r.reason || '—'}</td>
                <td className="small">{r.applied_to_approval_id ? `批准快照#${r.applied_to_approval_id}` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

/* ---------------- 决定信 ---------------- */
function DecisionTab({ d }: { d: any }) {  if (!d.decisions.length) return <Card><Empty text="主编尚未签发决定。责任编辑须在两份有效报告齐备后提出建议，主编确认后决定信才会出现在这里。" /></Card>
  return (
    <div>
      {d.decisions.map((dec: any, i: number) => (
        <Card key={dec.id} title={`决定信 ${i + 1} · ${dec.decision_label}`}
          extra={<StatusPill label={dec.decision_label} color={DECISION_COLOR[dec.decision]} />}>
          <div className="small muted mb-0">签发人：{dec.chief_name}　签发时间（模拟）：{dec.issued_at.replace('T', ' ')}</div>
          <hr className="divider" />
          <DocText text={dec.letter} />
          {dec.requirements?.length > 0 && (
            <>
              <h4 style={{ margin: '14px 0 8px' }}>主编最终要求（正式返修须逐条回应）</h4>
              <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 2 }}>
                {dec.requirements.map((r: any) => <li key={r.id}>{r.content}</li>)}
              </ol>
            </>
          )}
        </Card>
      ))}
    </div>
  )
}
