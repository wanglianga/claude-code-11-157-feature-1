export interface FigureItem {
  id?: string
  kind?: string
  label?: string
  title?: string
  caption?: string
  description?: string
  rows?: string[][]
}

export function FigureList({ figures, compact }: { figures: FigureItem[]; compact?: boolean }) {
  if (!figures?.length) return <div className="empty">无图表清单</div>
  return (
    <div className="fig-list">
      {figures.map((f, i) => (
        <div className="fig-item" key={f.id || i}>
          <div><span className="fig-label">{f.label || `图${i + 1}`}</span>
            {f.title && <span className="fig-title">　{f.title}</span>}
          </div>
          {f.caption && <div className="fig-caption">{f.caption}</div>}
          {f.description && !compact && <div className="fig-caption muted">{f.description}</div>}
          {f.rows && f.rows.length > 0 && (
            <div className="table-wrap">
              <table className="fig-table">
                <tbody>
                  {f.rows.map((row, ri) => (
                    <tr key={ri}>{row.map((cell, ci) => <td key={ci}>{cell}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

export function DocText({ text, compact }: { text: string; compact?: boolean }) {
  return <div className={`doc-text ${compact ? 'compact' : ''}`}>{text}</div>
}
