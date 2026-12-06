import { useState } from 'react'
import { get, post, errText } from '../api'
import { useAuth } from '../auth'
import { Banner, Button, Card, Loading, useAsync } from '../components/ui'

interface ClockData {
  current_at: string
  display: string
  day_index: number
  weekday: string
  events: any[]
  swept_timeouts?: number
}

const SCRIPT_STEPS = [
  { day: '第1日', text: '作者投稿（正文残留实名/机构/邮箱）→ 编辑匿名扫描退回 → 作者补正 → 检查通过锁定 V1 → 核准候选（孙岚/何静姝命中回避表被拦）→ 邀请王佩珊、赵启铭。' },
  { day: '第2日', text: '王佩珊接受（重复接受幂等）；赵启铭拒绝 → 补邀李敬之接受占第2席；王佩珊提交报告建议合并图1/图2，编辑审看后【逐份开放】，作者当日可见。' },
  { day: '第3日', text: '作者保存准备稿并试改合并两图（两次保存留痕）；准备稿不产生新版本、不能正式提交。' },
  { day: '第5日', text: '李敬之提交相反意见：保留两图作对照；编辑开放后梳理分歧并提返修建议；主编当日签发返修决定，裁决保留两图并说明不采纳合并。' },
  { day: '第6日', text: '作者先存部分回复（可存不可交）→ 补齐 10 条逐点回应（合并项解释不采纳并回退试改，其余标位置）→ 提交 V2 形成第2轮。' },
  { day: '第8日', text: '第2轮匿名门通过 → 王、李对 V2 各出新报告 → 编辑建议接收 → 主编签发接收，全流程结束。' },
]

export default function CalendarPage() {
  const { user } = useAuth()
  const clock = useAsync<ClockData>(() => get('/demo/clock'), [])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ kind: 'info' | 'error' | 'success'; text: string } | null>(null)
  const [to, setTo] = useState('2026-03-03T10:00')
  const [confirmReset, setConfirmReset] = useState(false)

  const advance = async (body: any, label: string) => {
    setBusy(true); setMsg(null)
    try {
      const d = await post<ClockData>('/demo/clock/advance', body)
      clock.setData(d)
      setMsg({ kind: 'success', text: `${label} → ${d.display}${d.swept_timeouts ? `；自动处理超时 ${d.swept_timeouts} 份` : ''}` })
    } catch (e) {
      setMsg({ kind: 'error', text: errText(e) })
    } finally { setBusy(false) }
  }

  const reset = async () => {
    if (!confirmReset) { setConfirmReset(true); return }
    setBusy(true)
    try {
      await post('/demo/reset', { confirm: true })
      setConfirmReset(false)
      clock.reload()
      setMsg({ kind: 'success', text: '演示数据已重置为初始样例（第1日，含匿名残留投稿）' })
    } catch (e) { setMsg({ kind: 'error', text: errText(e) }) } finally { setBusy(false) }
  }

  return (
    <div>
      <div className="page-head">
        <h1>可推进模拟日历 · 操作时间线</h1>
        <p>所有业务时间戳由该时钟产生；推进日历时自动清扫超时邀约。当前以 {user?.role_label} 身份查看，时间线已按角色脱敏。</p>
      </div>

      {msg && <Banner kind={msg.kind}>{msg.text}</Banner>}

      <div className="grid-main-side">
        <div>
          <Card title="模拟时钟">
            {clock.loading || !clock.data ? <Loading /> : (
              <>
                <div className="clock-hero">
                  <div>
                    <div className="clock-big">{clock.data.current_at.replace('T', ' ')}</div>
                    <div className="clock-day">{clock.data.display} · {clock.data.weekday}</div>
                  </div>
                  <div className="cal-controls">
                    <Button size="sm" disabled={busy} onClick={() => advance({ hours: 1 }, '推进 1 小时')}>+1 小时</Button>
                    <Button size="sm" disabled={busy} onClick={() => advance({ days: 1 }, '推进 1 天')}>+1 天</Button>
                    <Button size="sm" disabled={busy} onClick={() => advance({ days: 3 }, '推进 3 天')}>+3 天</Button>
                    <input type="datetime-local" value={to} onChange={(e) => setTo(e.target.value)} style={{ width: 200 }} />
                    <Button size="sm" variant="secondary" disabled={busy}
                      onClick={() => advance({ to: to.length === 16 ? `${to}:00` : to }, '日历跳转')}>跳到指定时间</Button>
                    <Button size="sm" variant="danger" disabled={busy} onClick={reset}>
                      {confirmReset ? '再点确认重置' : '重置样例数据'}
                    </Button>
                  </div>
                </div>
                <Banner kind="info" >
                  建议按右侧“样例剧本逐日导航”操作：可用“跳到指定时间”直接定位第2/3/5/6/8日，
                  再到对应角色工作台执行真实操作；每一步都会写入下方时间线。
                </Banner>
              </>
            )}
          </Card>

          <Card title={`全平台事件时间线（最近 ${clock.data?.events?.length ?? 0} 条）`}>
            {clock.loading ? <Loading /> : (
              <div className="timeline">
                {(clock.data?.events || []).map((e) => (
                  <div key={e.id} className={`tl-item ${['decision', 'withdraw', 'report_release', 'anonymity_return'].includes(e.type) ? 'tl-key' : ''}`}>
                    <div className="tl-time">第 {e.day_index} 日 · {e.at.replace('T', ' ')} · {e.actor_name || '系统'}{e.role ? `（${roleLabel(e.role)}）` : ''}</div>
                    <div className="tl-title">{e.title}</div>
                    {e.detail && <div className="tl-detail">{e.detail}</div>}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="sticky-side">
          <Card title="样例剧本逐日导航">
            <div className="script-steps">
              {SCRIPT_STEPS.map((s) => (
                <div key={s.day} className="script-step">
                  <div className="ss-day">{s.day}</div>
                  <div className="ss-body">{s.text}</div>
                </div>
              ))}
            </div>
            <hr className="divider" />
            <p className="small muted mb-0">
              发放协议：本平台只采用<strong>“每份报告经编辑审看后单独开放”</strong>一种方式。
              第2日先开放的合并建议不代表返修决定；第5日主编裁决保留两图后，
              作者须在正式返修中回退第3日的合并试改或解释保留。
            </p>
          </Card>
        </div>
      </div>
    </div>
  )
}

function roleLabel(r: string) {
  return { author: '作者', editor: '编辑', reviewer: '审稿人', chief: '主编' }[r] || r
}
