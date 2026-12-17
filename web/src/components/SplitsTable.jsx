// The per-kilometre table and its pace chart, drawn from the table the server computes.
//
// Columns are the ones a runner reads: the split, its time, its pace, the climb inside it and the
// heart rate across it. Strides are not here because no parser we have records running cadence,
// and a column of dashes says less than no column at all: the view drops it unless the server
// says it has the numbers (table.stridesAvailable).
import { t } from '../lib/i18n.js'

const clock = seconds => {
  const total = Math.round(Number(seconds) || 0)
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

const paceUnit = unit => (unit === 'mi' ? '/mi' : '/km')

function PaceChart({ splits, fastestIndex, unit }) {
  if (!splits.length) return null
  const paces = splits.map(row => Number(row.pace_s_per_km) || 0)
  const slowest = Math.max(...paces)
  const fastest = Math.min(...paces)
  const span = Math.max(slowest - fastest, 1)
  const barHeight = 56
  return (
    <div role="img" aria-label={t('Pace for each split')} style={{ marginBottom: 4 }}>
      {/* The chart spans its container: one flex column per split, each bar capped at a width a
          thumb can read, so a wide screen shows a wide chart rather than a small one hugging the
          left edge. A faster split draws taller. */}
      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6, height: barHeight, width: '100%' }}>
        {splits.map(row => {
          const pace = Number(row.pace_s_per_km) || 0
          const height = slowest === fastest
            ? 70
            : 14 + ((slowest - pace) / span) * (100 - 14)
          const isFastest = fastestIndex != null && row.index === fastestIndex
          return (
            <div key={row.index} style={{ flex: 1, display: 'flex', justifyContent: 'center', alignItems: 'flex-end', height: '100%' }}>
              <div style={{
                width: 'min(100%, 26px)',
                height: `${height}%`,
                borderRadius: 3,
                background: isFastest ? 'var(--acc)' : 'var(--fill-ter, rgba(255,255,255,.22))',
              }} />
            </div>
          )
        })}
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4 }}>
        <span className="small muted">{clock(fastest)} {paceUnit(unit)}</span>
        <span className="small muted">{clock(slowest)} {paceUnit(unit)}</span>
      </div>
    </div>
  )
}

export default function SplitsTable({ table }) {
  if (!table || !table.splits || !table.splits.length) return null
  const unit = table.unit || 'km'
  const rows = table.splits
  const hasClimb = rows.some(row => row.elevation_gain_m != null || row.elevation_loss_m != null)
  const hasHr = rows.some(row => row.average_hr != null)
  const hasStrides = table.strides_available && rows.some(row => row.strides != null)

  const columns = ['minmax(64px, 1fr)', 'repeat(2, minmax(56px, 0.7fr))']
  if (hasClimb) columns.push('minmax(64px, 0.8fr)')
  if (hasHr) columns.push('minmax(52px, 0.6fr)')
  if (hasStrides) columns.push('minmax(52px, 0.6fr)')
  const grid = { display: 'grid', gridTemplateColumns: columns.join(' '), gap: 8, alignItems: 'baseline' }

  return (
    <div style={{ marginBottom: 16 }}>
      <div className="hdr" style={{ paddingInline: 0 }}>
        <h2 style={{ margin: 0 }}>{t('Splits')}</h2>
        <span className="small muted">{unit === 'mi' ? t('per mile') : t('per km')}</span>
      </div>
      <PaceChart splits={rows} fastestIndex={table.fastest_index} unit={unit} />
      <div style={{ ...grid, paddingBlock: 6, borderBottom: 'var(--hair) solid var(--sep-op)' }}>
        <span className="small muted">{t('Split')}</span>
        <span className="small muted" style={{ textAlign: 'right' }}>{t('Time')}</span>
        <span className="small muted" style={{ textAlign: 'right' }}>{t('Pace')} {paceUnit(unit)}</span>
        {hasClimb && <span className="small muted" style={{ textAlign: 'right' }}>{t('Climb')}</span>}
        {hasHr && <span className="small muted" style={{ textAlign: 'right' }}>{t('Heart rate')}</span>}
        {hasStrides && <span className="small muted" style={{ textAlign: 'right' }}>{t('Strides')}</span>}
      </div>
      {rows.map(row => {
        const isTail = row.label === '+'
        const gain = row.elevation_gain_m
        const loss = row.elevation_loss_m
        const climb = gain == null && loss == null
          ? '—'
          : [gain ? `+${Math.round(gain)}` : null, loss ? `−${Math.round(loss)}` : null].filter(Boolean).join(' ') || '0'
        return (
          <div key={row.index} style={{ ...grid, paddingBlock: 8, borderBottom: 'var(--hair) solid var(--sep-op)' }}>
            <span style={{ fontVariantNumeric: 'tabular-nums' }}>
              {isTail ? t('Last {0} m', Math.round(row.metres)) : `${row.label} ${unit === 'mi' ? 'mi' : 'km'}`}
            </span>
            <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{clock(row.seconds)}</span>
            <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums', fontWeight: table.fastest_index === row.index ? 600 : 400 }}>
              {clock(row.pace_s_per_km)}
            </span>
            {hasClimb && <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums', color: 'var(--label-2)' }}>{climb}</span>}
            {hasHr && <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums', color: 'var(--label-2)' }}>{row.average_hr ? `${row.average_hr}` : '—'}</span>}
            {hasStrides && <span style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums', color: 'var(--label-2)' }}>{row.strides ?? '—'}</span>}
          </div>
        )
      })}
    </div>
  )
}
