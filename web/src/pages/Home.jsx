import React, { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { IconPlus, IconMovie, IconRobot, IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconPlayerPlayFilled, IconLoader2, IconAlertTriangle } from '@tabler/icons-react'
import { get, STATUS, FORMAT_LABEL, STYLE_LABEL, usd, ago, STAGES } from '../api.js'
import { Badge, Bar, Btn, Chips, Empty, usePoll } from '../ui.jsx'

const PUB_ICONS = { telegram: IconBrandTelegram, youtube: IconBrandYoutube, instagram: IconBrandInstagram, tiktok: IconBrandTiktok }
const FILTERS = [['all', 'Все'], ['work', 'В работе'], ['review', 'Проверить'], ['done', 'Готовые'], ['failed', 'Ошибки']]

export function stageLabel(p) {
  if (p.status === 'review') return p.review === 'frames' ? 'Проверь кадры' : 'Проверь текст'
  if (p.status === 'failed') return 'Ошибка'
  if (p.status === 'done') return ''
  const s = STAGES.find(([k]) => k === p.stage)
  return s ? s[1] : ''
}

export default function Home() {
  const [items, setItems] = useState(null)
  const [stats, setStats] = useState(null)
  const [filter, setFilter] = useState('all')
  const nav = useNavigate()
  const busy = useRef(false)

  usePoll(async () => {
    const list = await get('/projects')
    busy.current = list.some((p) => ['running', 'queued'].includes(p.status))
    setItems(list)
  }, () => (busy.current ? 2500 : 8000), [])
  usePoll(async () => setStats(await get('/stats')), 30000, [])

  const counts = { work: 0, review: 0, done: 0, failed: 0 }
  ;(items || []).forEach((p) => {
    if (['running', 'queued'].includes(p.status)) counts.work++
    else if (p.status in counts) counts[p.status]++
  })
  const shown = (items || []).filter((p) => filter === 'all' || (filter === 'work' ? ['running', 'queued'].includes(p.status) : p.status === filter))

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Ролики</h1>
          <div className="hint">Мемы, мультики и факты — от идеи до публикации</div>
        </div>
        <span className="hide-m"><Btn kind="primary" icon={IconPlus} onClick={() => nav('/new')}>Новый ролик</Btn></span>
      </div>

      <div className="stats">
        <div className="stat">
          <div className="stat-label">Баланс Kie</div>
          <div className="stat-val">{stats ? (stats.balance_usd != null ? usd(stats.balance_usd) : '—') : <span className="skel-inline" />}</div>
          <div className={`hint ${stats?.balance_error ? 'err-text' : ''}`}>{stats?.balance_error ? 'нет ключа' : stats?.or_error === 'kie' ? 'единый баланс' : 'картинки и видео'}</div>
        </div>
        <div className="stat">
          {stats?.or_error === 'kie' ? (
            <>
              <div className="stat-label">Потрачено за месяц</div>
              <div className="stat-val">{usd(stats.month.usd)}</div>
              <div className="hint">за 7 дней {usd(stats.week.usd)}</div>
            </>
          ) : (
            <>
              <div className="stat-label">Баланс OpenRouter</div>
              <div className="stat-val">{stats ? (stats.or_balance != null ? usd(stats.or_balance) : '—') : <span className="skel-inline" />}</div>
              <div className={`hint ${stats?.or_error ? 'err-text' : ''}`}>{stats?.or_error ? (stats.or_error.includes('не задан') ? 'нет ключа' : 'не удалось узнать') : 'сценарии и идеи'}</div>
            </>
          )}
        </div>
        <div className="stat">
          <div className="stat-label">Потрачено сегодня</div>
          <div className="stat-val">{stats ? usd(stats.today.usd) : <span className="skel-inline" />}</div>
          <div className="hint">{stats?.or_error === 'kie' ? `роликов: ${stats?.counts?.done || 0}` : `за неделю ${stats ? usd(stats.week.usd) : '…'}`}</div>
        </div>
        <div className="stat">
          <div className="stat-label">Средний ролик</div>
          <div className="stat-val">{stats ? usd(stats.avg_video_usd) : <span className="skel-inline" />}</div>
          <div className="hint">{counts.work ? `в работе: ${counts.work}` : `готово: ${stats?.counts?.done || 0}`}</div>
        </div>
      </div>

      <div className="filters">
        <Chips value={filter} onChange={setFilter} options={FILTERS.map(([k, l]) => [k, k !== 'all' && counts[k] ? `${l} · ${counts[k]}` : l])} />
      </div>

      {items === null ? (
        <div className="grid">{[0, 1, 2, 3].map((i) => <div key={i} className="vcard skel" />)}</div>
      ) : shown.length === 0 ? (
        <Empty icon={filter === 'all' ? IconMovie : IconRobot} title={filter === 'all' ? 'Пока нет роликов' : 'Здесь пусто'}
          text={filter === 'all' ? 'Создай первый ролик или включи автопилот' : 'Роликов с таким статусом нет'}
          action={filter === 'all' && <Btn kind="primary" icon={IconPlus} onClick={() => nav('/new')}>Создать ролик</Btn>} />
      ) : (
        <div className="grid">
          {shown.map((p) => (
            <Link key={p.id} to={`/p/${p.id}`} className="vcard">
              <div className="vthumb">
                {p.cover ? <img src={p.cover} alt="" loading="lazy" /> : <div className="vthumb-empty"><IconMovie size={30} stroke={1.4} /></div>}
                <div className="vtop">
                  <Badge status={p.status} />
                  {p.autopilot && <span className="badge dark"><IconRobot size={13} />Авто</span>}
                </div>
                {p.status === 'done' && <div className="vplay"><IconPlayerPlayFilled size={22} /></div>}
                {['running', 'queued', 'review'].includes(p.status) && (
                  <div className="vprog">
                    <div className="vprog-row">
                      <span>{p.status === 'review' ? stageLabel(p) : <>{p.status === 'running' && <IconLoader2 size={13} className="spin" />}{stageLabel(p)}</>}</span>
                      {p.status !== 'review' && <b>{Math.round(p.progress)}%</b>}
                    </div>
                    <Bar value={p.progress} tone={p.status === 'review' ? 'amber' : ''} />
                  </div>
                )}
                {p.status === 'failed' && <div className="vprog err-box"><IconAlertTriangle size={14} /><span>{p.error || 'Ошибка'}</span></div>}
                {p.status === 'done' && p.duration > 0 && <span className="vdur">{Math.round(p.duration)} с</span>}
              </div>
              <div className="vbody">
                <div className="vtitle">{p.title}</div>
                <div className="vmeta">
                  <span>{FORMAT_LABEL[p.format]} · {STYLE_LABEL[p.style]}</span>
                </div>
                <div className="vfoot">
                  <span className="hint">{ago(p.created)} · {usd(p.credits * 0.005 + p.usd)}</span>
                  <span className="pubs">
                    {Object.entries(p.pubs || {}).map(([k, s]) => {
                      const I = PUB_ICONS[k]
                      return I ? <I key={k} size={15} className={`pub ${s}`} /> : null
                    })}
                  </span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

export { STATUS }
