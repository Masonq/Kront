import React, { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { IconPlus, IconMovie, IconRobot, IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconPlayerPlayFilled, IconLoader2, IconAlertTriangle, IconChevronRight, IconCheck, IconEye, IconSend, IconKey, IconPalette, IconBroadcast, IconSparkles, IconX } from '@tabler/icons-react'
import { get, STATUS, FORMAT_LABEL, STYLE_LABEL, usd, ago, STAGES } from '../api.js'
import { Badge, Bar, Btn, Chips, Empty, usePoll } from '../ui.jsx'

const PUB_ICONS = { telegram: IconBrandTelegram, youtube: IconBrandYoutube, instagram: IconBrandInstagram, tiktok: IconBrandTiktok }
const FILTERS = [['all', 'Все'], ['work', 'Делаются'], ['review', 'Ждут тебя'], ['unpub', 'Не опубликованы'], ['done', 'Готовые'], ['failed', 'Ошибки']]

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
  const [setup, setSetup] = useState(null)
  const [hideStart, setHideStart] = useState(() => { try { return localStorage.getItem('kadro_start_hidden') === '1' } catch { return false } })
  React.useEffect(() => {
    Promise.all([get('/settings'), get('/channels')]).then(([s, c]) => setSetup({
      key: !!s.kie_key || s.mock === '1', brand: !!(s.brand_handle || s.brand_logo),
      channels: ['telegram', 'youtube', 'instagram', 'tiktok'].some((k) => c[k]?.ok),
    })).catch(() => {})
  }, [])

  const counts = { work: 0, review: 0, done: 0, failed: 0, unpub: 0 }
  const unpub = (p) => p.status === 'done' && !Object.values(p.pubs || {}).includes('done')
  ;(items || []).forEach((p) => {
    if (['running', 'queued'].includes(p.status)) counts.work++
    else if (p.status in counts) counts[p.status]++
    if (unpub(p)) counts.unpub++
  })
  const shown = (items || []).filter((p) => filter === 'all' || (filter === 'work' ? ['running', 'queued'].includes(p.status) : filter === 'unpub' ? unpub(p) : p.status === filter))
  const next = [
    ['review', IconEye, 'amber', counts.review, (n) => `${n} ${plural(n, 'ролик ждёт', 'ролика ждут', 'роликов ждут')} твоей проверки`, 'Посмотри текст или картинки и нажми «Всё ок» — без этого ролик дальше не делается'],
    ['failed', IconAlertTriangle, 'red', counts.failed, (n) => `${n} ${plural(n, 'ролик остановился', 'ролика остановились', 'роликов остановились')} с ошибкой`, 'Открой и нажми «Продолжить» — готовые части не переделываются, деньги второй раз не тратятся'],
    ['unpub', IconSend, 'green', counts.unpub, (n) => `${n} ${plural(n, 'готовый ролик', 'готовых ролика', 'готовых роликов')} ещё не ${n === 1 ? 'опубликован' : 'опубликованы'}`, 'Отправь в каналы сразу или поставь в календарь'],
    ['work', IconLoader2, 'blue', counts.work, (n) => `${n} ${plural(n, 'ролик делается', 'ролика делаются', 'роликов делаются')} прямо сейчас`, 'Можно закрыть страницу — всё продолжится на сервере'],
  ].filter((x) => x[3] > 0)
  const steps = setup ? [
    ['key', IconKey, 'Подключить Kie.ai', 'Через него ИИ пишет сценарии, рисует и оживляет', '/settings', setup.key],
    ['brand', IconPalette, 'Оформить бренд', 'Ник канала и логотип — будут на каждом ролике', '/brand', setup.brand],
    ['channels', IconBroadcast, 'Подключить каналы', 'Telegram, YouTube, Instagram, TikTok — чтобы публиковать в один клик', '/channels', setup.channels],
    ['first', IconSparkles, 'Сделать первый ролик', 'Начни с черновика — это в 2 раза дешевле', '/new', (stats?.counts?.done || 0) > 0],
  ] : []
  const startOpen = setup && !hideStart && steps.some((x) => !x[5])
  const closeStart = () => { setHideStart(true); try { localStorage.setItem('kadro_start_hidden', '1') } catch { /* ok */ } }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Ролики</h1>
          <div className="hint">Все твои ролики: что делается, что ждёт тебя и что уже вышло</div>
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

      {startOpen && (
        <div className="start">
          <div className="start-head">
            <div><b>Запуск за 4 шага</b><span className="hint">Готово {steps.filter((x) => x[5]).length} из 4</span></div>
            <button className="icon-btn sm" onClick={closeStart} aria-label="Скрыть"><IconX size={16} /></button>
          </div>
          {steps.map(([k, I, t, d, to, ok]) => (
            <Link key={k} to={to} className={`start-row ${ok ? 'ok' : ''}`}>
              <span className="start-ico">{ok ? <IconCheck size={16} stroke={3} /> : <I size={18} />}</span>
              <span className="start-txt"><b>{t}</b><span className="hint">{d}</span></span>
              {!ok && <IconChevronRight size={18} className="dim" />}
            </Link>
          ))}
        </div>
      )}

      {next.length > 0 && (
        <div className="next">
          <div className="section-label">Что дальше</div>
          {next.map(([k, I, tone, n, title, d]) => (
            <button key={k} className={`next-row ${tone}`} onClick={() => setFilter(k)}>
              <span className="next-ico"><I size={18} className={k === 'work' ? 'spin' : ''} /></span>
              <span className="start-txt"><b>{title(n)}</b><span className="hint">{d}</span></span>
              <IconChevronRight size={18} className="dim" />
            </button>
          ))}
        </div>
      )}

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

function plural(n, one, few, many) {
  const a = n % 10, b = n % 100
  if (a === 1 && b !== 11) return one
  if (a >= 2 && a <= 4 && (b < 10 || b >= 20)) return few
  return many
}
