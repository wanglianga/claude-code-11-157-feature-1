import { useNavigate } from 'react-router-dom'
import { get, MS_STATUS_COLOR, recommendLabel } from '../api'
import { Banner, Card, Empty, Loading, StatusPill, useAsync } from '../components/ui'

export default function ChiefDashboard() {
  const nav = useNavigate()
  const ms = useAsync<{ manuscripts: any[] }>(() => get('/chief/manuscripts'), [])
  const pending = useAsync<{ pending: any[] }>(() => get('/chief/pending-decisions'), [])

  return (
    <div>
      <div className="page-head">
        <h1>主编工作台</h1>
        <p>统览全部稿件与编务状态；在责任编辑两份报告齐备并提出建议后，由您独立确认签发决定（不按意见票数自动判定）。</p>
      </div>

      <Card title={`待签发决定（${pending.data?.pending.length ?? 0}）`}>
        {pending.loading ? <Loading /> : !pending.data?.pending.length ? <Empty text="暂无待决轮次（需责任编辑提交处理建议）。" /> : (
          <div className="item-list">
            {pending.data.pending.map((p) => (
              <div key={p.round_id} className="item-card" onClick={() => nav(`/chief/manuscripts/${p.manuscript_id}`)}>
                <div className="ic-top">
                  <div>
                    <div className="small muted mono">{p.code} · 第 {p.seq} 轮</div>
                    <div className="ic-title" style={{ fontSize: 15 }}>{p.title}</div>
                  </div>
                  <StatusPill label={p.recommendation ? `编辑建议：${recommendLabel(p.recommendation)}` : '报告齐备'}
                    color={p.recommendation === 'accept' ? 'green' : p.recommendation === 'reject' ? 'red' : 'orange'} />
                </div>
                <div className="ic-meta">
                  <span>有效报告 {p.formal_report_count}/2</span>
                  {p.recommendation_rationale && <span style={{ maxWidth: 640 }}>理由：{p.recommendation_rationale.slice(0, 90)}…</span>}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="全部稿件">
        {ms.loading ? <Loading /> : (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>编号</th><th>标题</th><th>作者/机构</th><th>责任编辑</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                {(ms.data?.manuscripts || []).map((m) => (
                  <tr key={m.id}>
                    <td className="mono small">{m.code}</td>
                    <td><strong>{m.title}</strong><div className="small muted">{m.direction} · 第 {m.latest_round_status ? '有轮次' : '未开轮'}</div></td>
                    <td>{m.author_real_name}<div className="small muted">{m.author_institution}</div></td>
                    <td>{m.responsible_editor_name || <span className="muted">未分派</span>}</td>
                    <td><StatusPill label={m.status_label} color={MS_STATUS_COLOR[m.status]} /></td>
                    <td><button className="btn btn-primary btn-sm" onClick={() => nav(`/chief/manuscripts/${m.id}`)}>主编处理</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {ms.error && <Banner kind="error">{ms.error}</Banner>}
    </div>
  )
}
