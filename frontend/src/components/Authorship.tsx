import { useState } from 'react'
import { get, post, errText, CHANGE_KIND_LABELS, CHANGE_STATUS_COLOR, PKG_STATUS_COLOR } from '../api'
import { Banner, Button, Card, Empty, StatusPill, useAsync } from './ui'

/** 只读：已批准名单 vs 申请中名单（页面必须能区分） */
export function ApprovedVsProposed({ authorship }: { authorship: any }) {
  if (!authorship) return null
  const approved = authorship.approved || []
  const open = authorship.open_package
  const preview = authorship.preview
  const proposedNow = open?.proposed_list || preview?.proposed_list || null
  const diff = preview?.diff || null

  return (
    <Card title="正式署名 · 已批准名单与申请中名单分开呈现">
      <div className="grid-2">
        <div className="public-box">
          <div className="pb-title">✅ 已经批准的名单（当前正式生效）</div>
          {authorship.approved_at && <p className="small muted mb-0">批准于 {authorship.approved_at.replace('T', ' ')} · 批准人 {authorship.approved_by?.display_name || '—'}</p>}
          {approved.length === 0 && <Empty text="暂无正式快照" />}
          {approved.map((a: any, i: number) => (
            <div key={a.person_key || i} className="point">
              <span className="point-code" style={{ background: 'var(--green-soft)', color: 'var(--green)' }}>{i + 1}</span>
              <span className="point-content">
                <strong>{a.name}</strong>（{a.affiliation}）
                {a.role === 'corresponding' ? <StatusPill label="通讯作者" color="green" /> : null}
                {a.contribution && <div className="small muted">{a.contribution}</div>}
              </span>
            </div>
          ))}
        </div>
        <div className="confidential-box">
          <div className="cb-title">📝 申请中的名单（尚未生效，不得当作已批准）</div>
          {!proposedNow && <Empty text="当前没有进行的确认包或收集中的申请。" />}
          {proposedNow && (
            <>
              {open && <p className="small mb-0">确认包 #{open.seq} · {open.status_label} · 确认范围 {open.signature_scope_count} 人</p>}
              {preview?.conflicts?.length > 0 && <Banner kind="error">冲突：{preview.conflicts.map((c: any) => c.message).join('；')}</Banner>}
              {proposedNow.map((a: any, i: number) => {
                const isNew = diff?.added?.includes(a.person_key)
                const isReord = diff?.reordered
                return (
                  <div key={a.person_key || i} className="point">
                    <span className="point-code" style={{ background: 'var(--orange-soft)', color: 'var(--orange)' }}>{i + 1}</span>
                    <span className="point-content">
                      <strong>{a.name}</strong>（{a.affiliation}）
                      {a.role === 'corresponding' && <StatusPill label="通讯作者" color="orange" />}
                      {isNew && <StatusPill label="新增" color="blue" />}
                      {isReord && <StatusPill label="排序变化" color="gray" />}
                    </span>
                  </div>
                )
              })}
            </>
          )}
        </div>
      </div>
    </Card>
  )
}

/** 作者发起变更：先写一项申请（draft），再提交进入收集窗 */
export function AuthorChangeForm({ mid, onChanged }: { mid: number; onChanged: () => void }) {
  const [kind, setKind] = useState('add_author')
  const [form, setForm] = useState<any>({})
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: string; text: string } | null>(null)
  const set = (k: string, v: any) => setForm((s: any) => ({ ...s, [k]: v }))

  const create = async (submitNow: boolean) => {
    setBusy(true); setMsg(null)
    try {
      const body = { kind, ...form, order: form.orderText ? form.orderText.split(/[，,、]/).map((x: string) => x.trim()).filter(Boolean) : [] }
      const r = await post<any>(`/authorship/manuscripts/${mid}/requests`, body)
      if (submitNow) await post(`/authorship/requests/${r.id}/submit`, {})
      setMsg({ kind: 'success', text: submitNow ? '申请已提交进入收集窗（≤48h 内与其他兼容请求合并为一份完整名单后发出确认）。' : '已保存申请草稿，尚未进入收集窗。' })
      setForm({})
      onChanged()
    } catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  return (
    <Card title="发起署名变更申请">
      <Banner kind="info">
        本平台采用<strong>成包确认</strong>：首次发起确认前有≤48h 收集窗，兼容请求合并成一个确认包；
        合并后每人只确认一次完整名单。若请求之间目标矛盾（如各自要求不同人排第一），系统拒绝合并，须先协调。
      </Banner>
      {msg && <Banner kind={msg.kind === 'success' ? 'success' : 'error'}>{msg.text}</Banner>}
      <label className="field"><span className="field-label">变更类型</span>
        <select value={kind} onChange={(e) => { setKind(e.target.value); setForm({}) }}>
          {Object.entries(CHANGE_KIND_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>

      {kind === 'add_author' && (
        <>
          <div className="form-row">
            <label className="field"><span className="field-label">拟新增作者姓名 *</span><input value={form.target_name || ''} onChange={(e) => set('target_name', e.target.value)} /></label>
            <label className="field"><span className="field-label">机构 *</span><input value={form.target_affiliation || ''} onChange={(e) => set('target_affiliation', e.target.value)} /></label>
          </div>
          <label className="field"><span className="field-label">贡献说明 *</span><input value={form.add_contribution || ''} onChange={(e) => set('add_contribution', e.target.value)} /></label>
          <label className="field"><span className="field-label">拟授予角色</span>
            <select value={form.add_role || 'coauthor'} onChange={(e) => set('add_role', e.target.value)}>
              <option value="coauthor">共同作者</option><option value="corresponding">通讯作者（须写通讯责任）</option>
            </select>
          </label>
          {form.add_role === 'corresponding' && <label className="field"><span className="field-label">通讯责任 *</span><input value={form.add_corresponding_duty || ''} onChange={(e) => set('add_corresponding_duty', e.target.value)} /></label>}
          <label className="field"><span className="field-label">增加原因 *</span><input value={form.reason || ''} onChange={(e) => set('reason', e.target.value)} /></label>
          <label className="field"><span className="field-label">证明资料摘要 *</span><textarea rows={2} value={form.supporting || ''} onChange={(e) => set('supporting', e.target.value)} /></label>
        </>
      )}
      {kind === 'remove_author' && (
        <>
          <label className="field"><span className="field-label">拟删除作者姓名 *</span><input value={form.target_name || ''} onChange={(e) => set('target_name', e.target.value)} /></label>
          <label className="field"><span className="field-label">删除原因 *</span><input value={form.reason || ''} onChange={(e) => set('reason', e.target.value)} /></label>
          <label className="field"><span className="field-label">证明资料摘要 *</span><textarea rows={2} value={form.supporting || ''} onChange={(e) => set('supporting', e.target.value)} /></label>
        </>
      )}
      {kind === 'reorder' && (
        <label className="field"><span className="field-label">有序姓名列表（逗号分隔，须与最终成员一致）*</span><input value={form.orderText || ''} onChange={(e) => set('orderText', e.target.value)} placeholder="如：林知远，沈澜，周楚" /></label>
      )}
      {kind === 'change_corresponding' && (
        <>
          <label className="field"><span className="field-label">拟任通讯作者 *</span><input value={form.target_name || ''} onChange={(e) => set('target_name', e.target.value)} /></label>
          <label className="field"><span className="field-label">通讯责任 / 理由 *</span><input value={form.reason || ''} onChange={(e) => set('reason', e.target.value)} /></label>
        </>
      )}
      {kind === 'affiliation_fix' && (
        <>
          <label className="field"><span className="field-label">对象姓名 *</span><input value={form.target_name || ''} onChange={(e) => set('target_name', e.target.value)} /></label>
          <label className="field"><span className="field-label">新机构 *</span><input value={form.target_new_affiliation || ''} onChange={(e) => set('target_new_affiliation', e.target.value)} /></label>
        </>
      )}
      <label className="field"><span className="field-label">备注</span><input value={form.note || ''} onChange={(e) => set('note', e.target.value)} /></label>
      <div className="action-bar">
        <Button variant="secondary" disabled={busy} onClick={() => create(false)}>保存申请草稿</Button>
        <Button disabled={busy} onClick={() => create(true)}>提交进入收集窗</Button>
      </div>
    </Card>
  )
}

/** 编辑：收集窗预览、合并发出、身份邀请、核查批准、撤回 */
export function EditorPackagePanel({ mid, authorship, onChanged }: { mid: number; authorship: any; onChanged: () => void }) {
  const preview = useAsync<any>(() => get(`/authorship/manuscripts/${mid}/preview-bundle`), [mid, authorship?.open_package?.id])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: string; text: string } | null>(null)
  const [inviteKey, setInviteKey] = useState('')
  const open = authorship?.open_package

  const act = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true); setMsg(null)
    try { await fn(); setMsg({ kind: 'success', text: ok }); preview.reload(); onChanged() }
    catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  const issue = () => {
    const rid = preview.data?.requests?.[0]?.id
    if (rid) return act(() => post(`/authorship/manuscripts/${mid}/packages/issue`, { note: '收集窗结束合并发出' }),
      '确认包已发出：确认范围=旧名单∪拟定名单，全体相关人各确认一次')
    return act(() => post(`/authorship/manuscripts/${mid}/packages/issue`, { note: '发出确认包' }), '确认包已发出')
  }

  return (
    <Card title="署名变更办理（收集窗 / 确认包 / 批准）">
      {msg && <Banner kind={msg.kind === 'success' ? 'success' : 'error'}>{msg.text}</Banner>}
      {!open && (
        <>
          {preview.loading ? <div className="loading"><span className="spinner" />加载收集窗…</div> : (
            <>
              {preview.data?.requests?.length ? (
                <>
                  <Banner kind="info">收集窗内 {preview.data.requests.length} 项请求，窗口上限 {preview.data.window_hours} 小时；兼容请求将合并成一个确认包。</Banner>
                  {preview.data.conflicts?.length > 0
                    ? <Banner kind="error">无法合并：{preview.data.conflicts.map((c: any) => c.message).join('；')}。请让申请者先协调目标后再提交。</Banner>
                    : <Banner kind="success">可合并发出：合并后每人只确认一次完整结果。</Banner>}
                  <div className="item-list">
                    {preview.data.requests.map((r: any) => (
                      <div key={r.id} className="item-card">
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <div className="ic-title" style={{ fontSize: 14 }}>#{r.id} {r.kind_label} · {r.requested_by?.display_name}</div>
                          <StatusPill label={r.status_label} color={CHANGE_STATUS_COLOR[r.status]} />
                        </div>
                        <div className="small muted">{r.reason || r.note}</div>
                      </div>
                    ))}
                  </div>
                  <div className="action-bar">
                    <Button disabled={busy || !!preview.data.conflicts?.length} onClick={issue}>结束收集窗 · 合并发出确认包</Button>
                  </div>
                </>
              ) : <Empty text="当前没有收集中的署名变更申请。" />}
            </>
          )}
        </>
      )}

      {open && (
        <>
          <Banner kind="info">
            确认包 #{open.seq} · {open.status_label} · 确认范围 {open.signature_scope_count} 人
            {open.frozen && <>（内容已冻结，指纹 {open.content_hash}；已发出的包不可悄悄拼入新内容）</>}
          </Banner>
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>自然人</th><th>旧名单</th><th>拟定</th><th>角色</th><th>绑定账号</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                {open.signatures.map((s: any) => (
                  <tr key={s.id}>
                    <td><strong>{s.name}</strong><div className="small muted">{s.affiliation}</div></td>
                    <td>{s.in_old_list ? '是' : '—'}</td>
                    <td>{s.in_proposed_list ? '是' : '—'}</td>
                    <td className="small">{s.role === 'corresponding' ? '通讯' : '共同'}</td>
                    <td className="small">{s.account ? s.account.display_name : <span style={{ color: 'var(--red)' }}>未绑定</span>}</td>
                    <td><StatusPill label={s.status_label} color={s.status === 'confirmed' ? 'green' : s.status === 'rejected' ? 'red' : s.status === 'awaiting_invite' ? 'orange' : 'blue'} /></td>
                    <td>
                      {s.status === 'awaiting_invite' && <Button size="sm" variant="secondary" disabled={busy}
                        onClick={() => act(() => post(`/authorship/packages/${open.id}/invite`, { person_key: s.person_key }), `已向 ${s.name} 发送身份邀请并绑定账号`)}>发身份邀请</Button>}
                      {(s.in_proposed_list) && s.status !== 'confirmed' && <Button size="sm" variant="danger" disabled={busy}
                        onClick={() => act(() => post(`/authorship/packages/${open.id}/mark-left`, { person_key: s.person_key, reason: '离开作者团队' }), '已标记离开')}>离开团队</Button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {open.unresolved?.length > 0 && <Banner kind="warn">尚有 {open.unresolved.length} 人未确认：{open.unresolved.join('、')}。缺证/失联转待补证，不以超时视为赞成。</Banner>}
          {open.rejected_by?.length > 0 && <Banner kind="error">已有人拒绝：{open.rejected_by.join('、')}。确认包不能生效。</Banner>}
          <div className="action-bar">
            <Button variant="secondary" disabled={busy}
              onClick={() => act(() => post(`/authorship/packages/${open.id}/check`, { note: '贡献与证明资料核查通过' }), '贡献与证明资料已核查')}>核查贡献与证明资料</Button>
            <Button variant="success" disabled={busy || !open.can_approve}
              onClick={() => act(() => post(`/authorship/packages/${open.id}/approve`, { note: '全员同意并核查后批准', restart_review: true }), '确认包已批准生效（署名批准≠内容通过，新增实质贡献已另要求新稿/新轮）')}>批准生效（须全员已同意）</Button>
          </div>
          <hr className="divider" />
          <div className="cal-controls">
            <input placeholder="输入 person_key 发送身份邀请（如 p:周楚）" value={inviteKey} onChange={(e) => setInviteKey(e.target.value)} style={{ width: 300 }} />
            <Button size="sm" variant="secondary" disabled={busy || !inviteKey} onClick={() => act(() => post(`/authorship/packages/${open.id}/invite`, { person_key: inviteKey }), '身份邀请已发送')}>发送身份邀请</Button>
          </div>
        </>
      )}

      {authorship?.applied_package && (
        <div className="mt-12">
          <Button size="sm" variant="danger" disabled={busy}
            onClick={() => act(() => post(`/authorship/packages/${authorship.applied_package.id}/revert`, { reason: '后案撤回：恢复上一份批准快照' }), '已生效包已撤回，名单回退到上一份批准快照')}>撤回已生效包（后案撤回）</Button>
        </div>
      )}
    </Card>
  )
}

/** 作者本人待确认：确认包整份名单一次确认；或拒绝 */
export function MySignaturePanel({ mid, mySignatures, onChanged }: { mid: number; mySignatures: any[]; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: string; text: string } | null>(null)
  const [rejectReason, setRejectReason] = useState('')

  if (!mySignatures || mySignatures.length === 0) return null

  const act = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true); setMsg(null)
    try { await fn(); setMsg({ kind: 'success', text: ok }); onChanged() }
    catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  return (
    <Card title="我的署名确认待办">
      <Banner kind="warn">请确认整份拟议署名（不是只勾通讯作者）。您作为旧名单或拟定名单上的人，均需确认同一完整变更包。</Banner>
      {msg && <Banner kind={msg.kind === 'success' ? 'success' : 'error'}>{msg.text}</Banner>}
      {mySignatures.map((s: any) => {
        const pkg = s._package
        return (
          <div key={s.id} className="opinion" style={{ marginBottom: 10 }}>
            <div className="opinion-head">
              <span className="alias">{pkg?.manuscript?.code || ''} · 确认包 #{pkg?.seq}</span>
              <StatusPill label={s.status_label} color={s.status === 'confirmed' ? 'green' : s.status === 'rejected' ? 'red' : 'orange'} />
            </div>
            <div className="opinion-body">
              {pkg?.proposed_list && (
                <div className="small">
                  <strong>拟议名单：</strong>
                  {pkg.proposed_list.map((a: any, i: number) => (
                    <span key={a.person_key}>{i + 1}. {a.name}（{a.affiliation}）{a.role === 'corresponding' ? '【通讯】' : ''}{i < pkg.proposed_list.length - 1 ? '；' : ''}</span>
                  ))}
                </div>
              )}
              {s.can_confirm && (
                <>
                  <div className="action-bar">
                    <Button variant="success" disabled={busy} onClick={() => act(() => post(`/authorship/packages/${pkg.id}/confirm`, { note: '确认整份署名' }), '已确认整份拟议署名')}>确认整份署名</Button>
                  </div>
                  <div className="cal-controls">
                    <input placeholder="拒绝理由（必填）" value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} style={{ width: 320 }} />
                    <Button size="sm" variant="danger" disabled={busy || !rejectReason.trim()} onClick={() => act(() => post(`/authorship/packages/${pkg.id}/reject`, { reason: rejectReason }), '已拒绝；确认包不能生效')}>拒绝</Button>
                  </div>
                </>
              )}
            </div>
          </div>
        )
      })}
    </Card>
  )
}
