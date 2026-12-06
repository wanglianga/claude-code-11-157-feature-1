import { useNavigate } from 'react-router-dom'
import { get, ASG_STATUS_COLOR } from '../api'
import { Banner, Empty, Loading, StatusPill, useAsync } from '../components/ui'

export default function ReviewerDashboard() {
  const nav = useNavigate()
  const { data, loading, error } = useAsync<{ assignments: any[] }>(() => get('/reviewer/assignments'), [])
  const list = data?.assignments || []
  const pending = list.filter((a) => a.status === 'pending')

  return (
    <div>
      <div className="page-head">
        <h1>审稿人工作台（匿名评审）</h1>
        <p>您只能看到分派给自己的任务与匿名稿；作者实名身份表不会发送给审稿账号。请在回复时限内处理邀约。</p>
      </div>
      {pending.length > 0 && <Banner kind="warn">您有 {pending.length} 份邀约待回复，请及时接受或拒绝；超时将自动关闭并由编辑补人。</Banner>}
      {error && <Banner kind="error">{error}</Banner>}
      {loading ? <Loading /> : list.length === 0 ? <Empty text="当前没有评审任务。" /> : (
        <div className="item-list">
          {list.map((a) => (
            <div key={a.assignment_id} className="item-card" onClick={() => nav(`/reviewer/assignments/${a.assignment_id}`)}>
              <div className="ic-top">
                <div>
                  <div className="small muted mono">{a.manuscript.code} · 第 {a.round_seq} 轮 · {a.manuscript.version_label}</div>
                  <div className="ic-title">{a.manuscript.title}</div>
                </div>
                <StatusPill label={a.status_label} color={ASG_STATUS_COLOR[a.status]} />
              </div>
              <div className="ic-meta">
                <span>方向：{a.manuscript.direction}</span>
                <span>邀请时间：{a.invited_at.replace('T', ' ')}</span>
                <span>回复截止：{a.deadline_at.replace('T', ' ')}</span>
                {a.slot_no && <span>席位：第 {a.slot_no} 席（对作者显示为 审稿人 {a.slot_no === 1 ? 'A' : 'B'}）</span>}
              </div>
              <div className="ic-tags">
                {a.can_accept && <span className="btn btn-primary btn-sm">去回复邀请 →</span>}
                {a.status === 'accepted' && <span className="btn btn-secondary btn-sm">去提交报告 →</span>}
                {a.status === 'submitted' && <span className="btn btn-secondary btn-sm">查看/补充报告 →</span>}
                {a.status === 'withdrawn' && <span className="muted small">任务已关闭{a.report?.kind === 'late' ? '（含晚交记录）' : ''}</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
