import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  IconArrowLeft, IconRefresh, IconPlayerStop, IconTrash, IconCheck, IconDownload, IconSend,
  IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconPhoto, IconMovie, IconUser,
  IconLoader2, IconAlertTriangle, IconChevronDown, IconChevronUp, IconExternalLink, IconWand, IconDeviceFloppy, IconPlayerPlay,
  IconLanguage, IconUserPlus, IconSparkles, IconCalendarPlus, IconPlus, IconScissors, IconX, IconMessage2, IconMapPin, IconAspectRatio, IconMovieOff, IconPlayerTrackNext, IconSparkles as IconMagic, IconThumbUp, IconThumbDown,
} from '@tabler/icons-react'
import { get, post, put, del, usd, STAGES, FORMAT_LABEL, STYLE_LABEL } from '../api.js'
import { fmtNum, Ava, AutoText, Badge, Bar, Btn, Card, Chips, Field, Modal, Seg, Toggle, VoicePick, fmtDate, fmtTime, fromLocalInput, toLocalInput, usePoll, useToast } from '../ui.jsx'
import { stageLabel } from './Home.jsx'

const PLAT = [
  ['telegram', 'Telegram', IconBrandTelegram],
  ['youtube', 'YouTube', IconBrandYoutube],
  ['instagram', 'Instagram', IconBrandInstagram],
  ['tiktok', 'TikTok', IconBrandTiktok],
]

function assetMap(p) {
  const m = {}
  ;(p.assets || []).forEach((a) => { m[`${a.kind}:${a.key}`] = a })
  return m
}

function AssetState({ a }) {
  if (!a) return <span className="astate muted">ожидает</span>
  if (a.status === 'done') return <span className="astate green"><IconCheck size={13} />готово</span>
  if (a.status === 'working') return <span className="astate blue"><IconLoader2 size={13} className="spin" />генерация</span>
  if (a.status === 'failed') return <span className="astate red" title={a.error}><IconAlertTriangle size={13} />ошибка</span>
  if (a.error) return <span className="astate amber" title={a.error}><IconRefresh size={13} />повтор</span>
  return <span className="astate muted">в очереди</span>
}

function SceneStatus({ fr, cl }) {
  const w = (a) => a && ['working', 'pending'].includes(a.status)
  let t = null
  if (fr?.status === 'failed' || cl?.status === 'failed') t = ['red', <IconAlertTriangle size={13} key="i" />, 'ошибка']
  else if (fr?.status === 'working') t = ['blue', <IconLoader2 size={13} className="spin" key="i" />, 'рисую кадр']
  else if (cl?.status === 'working') t = ['blue', <IconLoader2 size={13} className="spin" key="i" />, 'делаю видео']
  else if (w(fr) || w(cl) || (fr && !cl)) t = ['muted', null, 'в очереди']
  else if (fr?.status === 'done' && cl?.status === 'done') t = ['green', <IconCheck size={13} key="i" />, 'готово']
  if (!t) return <span className="scene-status" />
  return <span className={`scene-status ${t[0]}`}>{t[1]}{t[2]}</span>
}

const low = (t) => (t ? t[0].toLowerCase() + t.slice(1) : t)

function QaNote({ fr, cl }) {
  const items = [[fr, 'кадре'], [cl, 'видео']].filter(([a]) => a?.qa && a.qa.ok === false)
  if (!items.length) return null
  return (
    <div className="qa-note">
      <IconAlertTriangle size={14} />
      <span>
        {items.map(([a, w]) => `В ${w}: ${low(((a.qa.issues || []).join(', ') || (a.qa.text ? 'лишний текст' : 'возможен брак')).replace(/\.$/, ''))}`).join('. ')}.
        {' '}ИИ уже пробовал переделать — если мешает, нажми «{items[0][1] === 'кадре' ? 'Кадр' : 'Видео'}».
      </span>
    </div>
  )
}

function Trim({ sid, dur, value, onCommit, disabled }) {
  const max = Math.max(0.2, Math.min(3, (dur || 4) / 2 - 0.3))
  const [v, setV] = useState(value || [0, 0])
  useEffect(() => { setV(value || [0, 0]) }, [value?.[0], value?.[1]])
  const commit = () => onCommit(sid, v)
  return (
    <div className="trim">
      <label><span>Начало −{v[0].toFixed(1)} с</span>
        <input type="range" className="range" min="0" max={max} step="0.1" value={v[0]} disabled={disabled}
          onChange={(e) => setV([parseFloat(e.target.value), v[1]])} onMouseUp={commit} onTouchEnd={commit} onKeyUp={commit} />
      </label>
      <label><span>Конец −{v[1].toFixed(1)} с</span>
        <input type="range" className="range" min="0" max={max} step="0.1" value={v[1]} disabled={disabled}
          onChange={(e) => setV([v[0], parseFloat(e.target.value)])} onMouseUp={commit} onTouchEnd={commit} onKeyUp={commit} />
      </label>
    </div>
  )
}

export default function Project() {
  const { id } = useParams()
  const nav = useNavigate()
  const toast = useToast()
  const [p, setP] = useState(null)
  const [draft, setDraft] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [channels, setChannels] = useState(null)
  const [meta, setMeta] = useState(null)
  const [music, setMusic] = useState([])
  const [logOpen, setLogOpen] = useState(false)
  const [viewer, setViewer] = useState(null)
  const [confirmDel, setConfirmDel] = useState(false)
  const [sched, setSched] = useState(null)
  const [trimOpen, setTrimOpen] = useState({})
  const [vol, setVol] = useState(null)
  const [focus, setFocus] = useState(null)
  const wide = typeof window !== 'undefined' && window.matchMedia('(min-width: 1000px)').matches
  const [tab, setTab] = useState(wide ? 'scenes' : 'video')
  const rtab = wide && tab === 'video' ? 'scenes' : tab
  useEffect(() => { if (p?.status === 'review' && !wide) setTab('scenes') }, [p?.status, p?.review])
  const chatRef = useRef(null)
  const live = useRef(false)
  const dirtyRef = useRef(false)
  dirtyRef.current = dirty

  const load = async () => {
    const d = await get(`/projects/${id}`)
    live.current = ['running', 'queued'].includes(d.status) || d.running || Object.values(d.pubs || {}).some((x) => x.status === 'working')
    setP(d)
    if (!dirtyRef.current) setDraft(JSON.parse(JSON.stringify(d.script || {})))
  }
  usePoll(load, () => (live.current ? 2000 : 10000), [id])
  useEffect(() => {
    get('/channels').then(setChannels).catch(() => {})
    get('/meta').then(setMeta).catch(() => {})
    get('/music').then(setMusic).catch(() => {})
  }, [])

  if (!p || !draft || String(p.id) !== String(id)) return <div className="page"><div className="skel" style={{ height: 60 }} /><div className="skel" style={{ height: 420, marginTop: 16 }} /></div>

  const am = assetMap(p)
  const busy = ['running', 'queued'].includes(p.status) || p.running
  const editable = !busy
  const sc = draft
  const chars = sc.characters || []
  const scenes = sc.scenes || []
  const charName = (cid) => (cid === 'narrator' ? 'Рассказчик' : chars.find((c) => c.id === cid)?.name || '—')
  const fixedVoices = p.voice_mode === 'fixed' && p.format === 'dialog'

  const upd = (fn) => { setDraft((d) => { const n = JSON.parse(JSON.stringify(d)); fn(n); return n }); setDirty(true) }
  const saveScript = async () => {
    try {
      await put(`/projects/${id}/script`, { script: draft })
      setDirty(false)
      toast(p.status === 'done' ? 'Сохранено — переделаю только изменённое' : 'Сценарий сохранён')
      await load()
    } catch (e) { toast(e.message, 'err') }
  }
  const act = (path, body, msg) => async () => {
    try { await post(`/projects/${id}/${path}`, body || {}); msg && toast(msg); await load() } catch (e) { toast(e.message, 'err') }
  }
  const opt = (body, msg) => post(`/projects/${id}/options`, body).then((r) => { toast(r?.saved_only ? 'Сохранено — применится, когда ролик будет готов. Ничего не запускаю' : msg); load() }).catch((e) => toast(e.message, 'err'))
  const approveScript = async () => {
    if (dirty) await saveScript()
    await act('approve', { what: 'script' }, 'Поехали — генерирую')()
  }
  const remove = async () => { await del(`/projects/${id}`); toast('Ролик удалён'); nav('/') }
  const translate = async () => {
    const lang = p.lang === 'ru' ? 'en' : 'ru'
    try {
      toast('Перевожу сценарий…')
      const r = await post(`/projects/${id}/translate`, { lang })
      setDirty(false)
      nav(`/p/${r.id}`)
    } catch (e) { toast(e.message, 'err') }
  }
  const toCast = async (cid) => {
    try { await post(`/projects/${id}/to_cast`, { char_id: cid }); toast('Герой в труппе — выбирай его в новых роликах') } catch (e) { toast(e.message, 'err') }
  }
  const move = (i, dir) => upd((d) => { const s = d.scenes; const j = i + dir; if (j < 0 || j >= s.length) return; [s[i], s[j]] = [s[j], s[i]] })
  const removeScene = (i) => upd((d) => { d.scenes.splice(i, 1) })
  const addScene = () => upd((d) => {
    const last = d.scenes[d.scenes.length - 1] || {}
    d.scenes.push({ id: '', in_shot: last.in_shot || [], shot: '', action: '', camera: 'medium shot', speaker: p.format === 'fact' ? 'narrator' : (last.speaker || ''), line: '', emotion: '' })
  })
  const toLocation = async () => {
    try { await post(`/projects/${id}/to_location`, { name: p.title }); toast('Место сохранено в «Локации»') } catch (e) { toast(e.message, 'err') }
  }
  const nextEpisode = async () => {
    try { const r = await post(`/series/${p.series.id}/next`, {}); toast('Пишу следующую серию'); nav(`/p/${r.id}`) } catch (e) { toast(e.message, 'err') }
  }
  const askScene = (sid) => {
    setFocus(sid)
    setTab('director')
    setTimeout(() => { chatRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }); chatRef.current?.querySelector('textarea')?.focus() }, 50)
  }
  const tabsEl = (where) => (
<div className={`ptabs ${where}`}>
        {[['video', 'Ролик', null], ['scenes', remix ? 'Кадры' : motion ? 'Сцена' : 'Сцены', scenes.length || null], ['director', 'Правки', null], ['publish', 'Выложить', Object.values(p.pubs || {}).filter((x) => x.status === 'done').length || null]]
          .filter(([k]) => !(k === 'director' && locked))
          .map(([k, l, n]) => (
            <button key={k} className={`${rtab === k ? 'on' : ''} ${k === 'video' ? 'm-only' : ''}`} onClick={() => setTab(k)}>{l}{n ? <span className="ptab-n">{n}</span> : null}</button>
          ))}
      </div>
  )
  const sp = p.scene_prices || {}
  const price = (v) => (v > 0 ? usd(v) : 'бесплатно')
  const commitTrim = (sid, v) => opt({ trim: { [sid]: v } }, 'Пересобираю — без генерации')

  const stageIdx = Math.max(0, STAGES.findIndex(([k]) => k === (p.status === 'done' ? 'done' : p.stage)))
  const stages = STAGES.filter(([k]) => (k !== 'voice' || p.format === 'fact' || fixedVoices) && (k !== 'script' || p.format !== 'motion'))
  const motion = p.format === 'motion'
  const remix = p.format === 'remix'
  const locked = motion || remix
  const frame1 = scenes[0] && am[`frame:${scenes[0].id}`]
  const cost = p.credits * 0.005 + p.usd
  const isDraft = p.quality === 'draft'
  const musicVal = p.music_mode || 'off'
  const volNow = vol ?? p.music_volume

  return (
    <div className="page wide">
      <div className="proj-head">
        <Link to="/" className="back"><IconArrowLeft size={18} />Ролики</Link>
        <div className="proj-title-row">
          <h1 className="proj-title">{p.title}</h1>
          <Badge status={p.status} />
        </div>
        <div className="proj-meta">
          <span>{FORMAT_LABEL[p.format]}</span><span>{STYLE_LABEL[p.style]}</span><span>{p.lang === 'ru' ? 'Русский' : 'English'}</span>
          {isDraft && <span className="pill-amber">Черновик</span>}
          {p.series && <span className="pill-blue"><Link to="/cast?tab=series" style={{ color: 'inherit', textDecoration: 'none' }}>{p.series.name} · серия {p.series.n}</Link></span>}
          {p.location && <span className="meta-ico"><IconMapPin size={13} />{p.location.name}</span>}
          <span>Потрачено {usd(cost)}</span>{p.duration > 0 && <span>{Math.round(p.duration)} с</span>}
        </div>
        <div className="proj-actions">
          {busy && <Btn small icon={IconPlayerStop} onClick={act('stop', {}, 'Остановлено')}>Стоп</Btn>}
          {['failed', 'stopped'].includes(p.status) && <Btn small kind="primary" icon={IconRefresh} onClick={act('retry', {}, 'Продолжаю с места остановки')}>Продолжить</Btn>}
          {p.final && <Btn small icon={IconDownload} onClick={() => saveVideo(p.final, `kadro_${p.id}.mp4`, toast)}>{canShareFiles() ? 'Сохранить в Фото' : 'Скачать'}</Btn>}
          {p.status === 'done' && p.series && <Btn small kind="primary" icon={IconPlayerTrackNext} onClick={nextEpisode}>Следующая серия</Btn>}
          {frame1?.url && !motion && !p.location && <Btn small icon={IconMapPin} onClick={toLocation} title="Сохранить место первой сцены для других роликов">В локации</Btn>}
          {p.status === 'done' && !motion && <Btn small icon={IconLanguage} onClick={translate}>{p.lang === 'ru' ? 'Версия на English' : 'Версия на русском'}</Btn>}
          <Btn small kind="ghost danger" icon={IconTrash} onClick={() => setConfirmDel(true)}>Удалить</Btn>
        </div>
        {p.status === 'failed' && p.error && <div className="err-box big"><IconAlertTriangle size={18} /><span>{p.error}</span></div>}
      </div>

      {p.status === 'review' && p.review === 'script' && (
        <div className="review">
          <div><b>Проверь текст ролика</b><div className="hint">{p.variants?.length > 1 ? 'ИИ написал несколько вариантов и выбрал лучший. Можешь выбрать другой и поправить реплики во вкладке «Сцены».' : 'Поправь реплики и голоса во вкладке «Сцены».'} Пока потрачены только центы на текст — картинки и видео ещё не заказаны.</div>
            {p.plan && <div className="plan-line">Дальше: {p.plan.scenes} {p.plan.scenes === 1 ? 'сцена' : p.plan.scenes < 5 ? 'сцены' : 'сцен'} · ≈ {p.plan.seconds} с · будет потрачено <b>≈ {usd(p.plan.usd)}</b></div>}
            {p.plan?.warnings?.map((w, i) => <div key={i} className="qa-note plan-warn"><IconAlertTriangle size={14} /><span>{w}</span></div>)}
          </div>
          <div className="review-actions">
            <Btn icon={IconWand} onClick={act('rescript', {}, 'Пишу новые варианты')}>Написать заново</Btn>
            <Btn kind="primary" icon={IconCheck} onClick={approveScript}>Всё ок — делать</Btn>
          </div>
        </div>
      )}
      {p.variants?.length > 1 && (p.status === 'review' && p.review === 'script') && (
        <div className="variants">
          {p.variants.map((v, n) => (
            <button key={n} className={`variant ${p.variant === n ? 'on' : ''}`} onClick={async () => {
              if (p.variant === n) return
              if (dirty && !window.confirm('Несохранённые правки пропадут. Выбрать вариант?')) return
              try { await post(`/projects/${id}/variant`, { n }); setDirty(false); dirtyRef.current = false; toast(`Вариант ${n + 1}`); await load() } catch (e) { toast(e.message, 'err') }
            }}>
              <span className="variant-top"><b>Вариант {n + 1}</b>{v.score > 0 && <span className={`score ${v.score >= 8 ? 'hot' : ''}`}>{v.score}</span>}{p.variant === n && <span className="variant-on"><IconCheck size={14} stroke={3} /></span>}</span>
              {v.top_text && <span className="variant-tt">{v.top_text}</span>}
              <span className="variant-lines">{v.lines.slice(0, 2).map((l, i) => <span key={i}>— {l}</span>)}{v.lines.length > 3 && <span className="dim">…</span>}{v.lines.length > 2 && <span className="punch">— {v.lines[v.lines.length - 1]}</span>}</span>
              {v.why && <span className="hint">{v.why}</span>}
            </button>
          ))}
        </div>
      )}
      {p.status === 'review' && p.review === 'frames' && (
        <div className="review">
          <div><b>Проверь картинки сцен</b><div className="hint">Не нравится картинка — нажми «Кадр» у сцены, нарисую заново. Видео стоит дороже, поэтому смотрим до него.</div></div>
          <div className="review-actions"><Btn kind="primary" icon={IconPlayerPlay} onClick={act('approve', { what: 'frames' }, 'Оживляю сцены')}>Всё ок — оживить</Btn></div>
        </div>
      )}
      {isDraft && p.status === 'done' && (
        <div className="review upgrade">
          <div><b>Это черновик — дешёвое качество</b><div className="hint">Нравится? Переделаю только видео сцен в хорошем качестве. Текст, герои, картинки и музыка останутся — за них второй раз не платишь.</div></div>
          <div className="review-actions"><Btn kind="primary" icon={IconSparkles} onClick={act('upgrade', {}, 'Делаю хорошее качество')}>В хорошем качестве · ≈ {usd(p.upgrade_usd)}</Btn></div>
        </div>
      )}

      {tabsEl('m-only')}
      <div className={`proj-grid tab-${rtab} ${p.final ? '' : 'nofinal'}`}>
        <div className="proj-left">
          <div className="player">
            {p.final ? (
              <video key={p.final} src={p.final} controls playsInline poster={p.cover || undefined} />
            ) : (
              <div className="player-empty">
                {busy ? <><IconLoader2 size={28} className="spin" /><span>{stageLabel(p)} · {Math.round(p.progress)}%</span></> : <><IconMovie size={30} stroke={1.4} /><span>Ролик появится здесь</span></>}
              </div>
            )}
          </div>

          {p.final && (
            <div className="vote-bar">
              <span>Смешно получилось?</span>
              <span className="hint">ИИ учится на твоих оценках</span>
              <div className="votes">
                <button className={`vote ${p.vote > 0 ? 'on' : ''}`} onClick={() => post('/humor', { project_id: p.id, vote: 1 }).then(() => { toast('Запомнил — буду писать в таком духе'); load() })} aria-label="Смешно"><IconThumbUp size={18} /></button>
                <button className={`vote ${p.vote < 0 ? 'on bad' : ''}`} onClick={() => post('/humor', { project_id: p.id, vote: -1 }).then(() => { toast('Понял — такой юмор больше не пишу'); load() })} aria-label="Не смешно"><IconThumbDown size={18} /></button>
              </div>
            </div>
          )}
          {p.final && (
            <div className="subs-bar">
              <div className="subs-head"><span>Субтитры</span><span className="hint">{busy ? (p.stage === 'render' ? 'Пересобираю…' : 'ролик ещё делается') : 'меняется бесплатно'}</span></div>
              <Seg value={p.opts?.sub_mode || 'auto'} onChange={(v) => opt({ sub_mode: v }, v === 'none' ? 'Убираю субтитры' : 'Меняю субтитры')}
                options={[['auto', 'Авто'], ['word', 'По слову'], ['phrase', 'Фразами'], ['none', 'Выкл']]} />
              <div className="subs-head second"><span>Музыка</span><span className="hint">{musicVal === 'ai' && !am['music:bg'] ? 'трек ≈ $0.06' : 'тише под речью'}</span></div>
              <select className="input small" value={musicVal} onChange={(e) => opt({ music: e.target.value }, e.target.value === 'off' ? 'Убираю музыку' : 'Ставлю музыку')}>
                <option value="ai">ИИ-трек под настроение</option>
                {music.map((m) => <option key={m.id} value={`lib:${m.id}`}>{m.name}</option>)}
                <option value="off">Без музыки</option>
              </select>
              {musicVal !== 'off' && (
                <label className="vol">
                  <span>Громкость</span><b>{Math.round(volNow / 0.6 * 100)}%</b>
                  <input type="range" className="range" min="0.02" max="0.6" step="0.02" value={volNow}
                    onChange={(e) => setVol(parseFloat(e.target.value))}
                    onMouseUp={() => vol != null && opt({ music_volume: vol }, 'Меняю громкость')} onTouchEnd={() => vol != null && opt({ music_volume: vol }, 'Меняю громкость')} />
                </label>
              )}
              {p.format === 'fact' && (
                <>
                  <div className="subs-head second"><span>Оживление</span><span className="hint">{p.fact_mode === 'kenburns' ? 'видео только в 2 главных сценах' : 'каждая сцена — настоящее видео · дороже'}</span></div>
                  <Seg value={p.fact_mode} onChange={(v) => post(`/projects/${id}/fact_mode`, { mode: v }).then(() => { toast(v === 'veo' ? 'Оживляю все сцены видео' : 'Картинки с движением — пересобираю бесплатно'); load() })}
                    options={[['kenburns', 'Картинки с движением'], ['veo', 'Всё видео']]} />
                </>
              )}
              <div className="fx-row">
                <Toggle value={p.fx} onChange={(v) => opt({ fx: v ? 'on' : 'off' }, v ? 'Включаю эффекты' : 'Убираю эффекты')} label="Эффекты" hint="Камера приближается на смешном моменте, звуки «бум» и смех" />
              </div>
            </div>
          )}

          <Stages p={p} am={am} motion={motion} fixedVoices={fixedVoices} logOpen={logOpen} setLogOpen={setLogOpen} />
          {p.final && <AspectCard p={p} reload={load} />}
        </div>

        <div className="proj-right">
          {tabsEl('d-only')}
          {rtab === 'director' && (scenes.length > 0 && !(p.status === 'review' && p.review === 'script')
            ? <div ref={chatRef}><DirectorCard p={p} id={id} reload={load} focus={focus} setFocus={setFocus} busy={busy} scenes={scenes} /></div>
            : rtab === 'director' && <Card title="Правки словами"><p className="hint">Появится, когда будет готов и одобрен текст ролика. Здесь можно словами попросить поменять ролик — я скажу цену до запуска.</p></Card>)}
          {rtab === 'publish' && (
            <>
          <Card title="Публикация" sub={p.final ? 'Сейчас или по расписанию' : 'Станет доступна, когда ролик будет готов'}>
            <div className="pub-list">
              {PLAT.map(([k, l, I]) => {
                const st = p.pubs?.[k]
                const conn = channels?.[k]?.ok
                return (
                  <div key={k} className="pub-row">
                    <span className="pub-name"><I size={20} />{l}</span>
                    <span className="pub-st">
                      {st?.status === 'done' && (st.url ? <a href={st.url} target="_blank" rel="noreferrer" className="astate green"><IconCheck size={13} />опубликовано<IconExternalLink size={12} /></a> : <span className="astate green"><IconCheck size={13} />{k === 'tiktok' ? 'в черновиках' : 'опубликовано'}</span>)}
                      {st?.status === 'working' && <span className="astate blue"><IconLoader2 size={13} className="spin" />отправка</span>}
                      {st?.status === 'failed' && <span className="astate red" title={st.error}><IconAlertTriangle size={13} />{st.error?.slice(0, 40)}</span>}
                      {!st && !conn && <Link to="/channels" className="hint link">подключить</Link>}
                    </span>
                    {conn && p.final && <Btn small icon={IconSend} onClick={() => post(`/projects/${id}/publish`, { platforms: [k] }).then(() => { toast(`Отправляю в ${l}`); load() })}>{st?.status === 'done' ? 'Ещё раз' : 'Отправить'}</Btn>}
                  </div>
                )
              })}
            </div>
            {p.stats?.length > 0 && (
              <div className="pstats">
                {p.stats.map((s) => (
                  <div key={s.platform}><span className="hint">{({ youtube: 'YouTube', instagram: 'Instagram' })[s.platform] || s.platform}</span><b>{fmtNum(s.views)}</b><span className="hint">{fmtNum(s.likes)} ♥</span></div>
                ))}
              </div>
            )}
            {(p.schedule || []).map((s) => (
              <div key={s.id} className="sched-row">
                <IconCalendarPlus size={16} />
                <span>{fmtDate(s.at)}, {fmtTime(s.at)}</span>
                <button className="icon-btn sm" onClick={async () => { await del(`/schedule/${s.id}`); toast('Снято с расписания'); load() }} aria-label="Снять"><IconX size={16} /></button>
              </div>
            ))}
            {p.final && channels && PLAT.some(([k]) => channels[k]?.ok) && (
              <div className="pub-actions">
                <Btn kind="primary" icon={IconSend} onClick={() => post(`/projects/${id}/publish`, {}).then(() => { toast('Публикую во все каналы'); load() })}>Везде сейчас</Btn>
                <Btn icon={IconCalendarPlus} onClick={() => setSched({ at: toLocalInput(Date.now() / 1000 + 3600), platforms: PLAT.filter(([k]) => channels[k]?.ok).map(([k]) => k) })}>Запланировать</Btn>
              </div>
            )}
            <Toggle value={p.publish_auto} onChange={(v) => post(`/projects/${id}/options`, { publish_auto: v }).then(load)} label="Опубликовать автоматически, когда будет готов" />
          </Card>

          <PostCard p={p} reload={load} />
            </>
          )}
          {rtab === 'scenes' && chars.length > 0 && (
            <Card title="Герои" sub={fixedVoices ? 'Выглядит и звучит одинаково во всех сценах' : 'Выглядит одинаково во всех сценах'}>
              <div className="chars">
                {chars.map((c, i) => {
                  const a = am[`char:${c.id}`]
                  return (
                    <div key={c.id} className="char">
                      <button className="char-sheet" onClick={() => a?.url && setViewer({ type: 'img', url: a.url })} aria-label="Открыть картинку героя">
                        {a?.url ? <img src={a.url} alt="" /> : <span className="char-empty">{a?.status === 'working' ? <IconLoader2 size={22} className="spin" /> : <IconUser size={26} stroke={1.4} />}</span>}
                        {a && a.status !== 'done' && <span className="char-state"><AssetState a={a} /></span>}
                      </button>
                      <div className="char-body">
                        <input className="input bare strong" value={c.name} disabled={!editable} onChange={(e) => upd((d) => { d.characters[i].name = e.target.value })} />
                        {fixedVoices && meta && (
                          <VoicePick meta={meta} value={c.voice_id} disabled={!editable} onChange={(v) => upd((d) => { d.characters[i].voice_id = v })} />
                        )}
                        <details className="scene-more">
                          <summary>Как выглядит <IconChevronDown size={14} /></summary>
                          <AutoText className="input small" value={c.look} disabled={!editable} onChange={(e) => upd((d) => { d.characters[i].look = e.target.value })} placeholder="Внешность" />
                          <span className="hint tiny">Описание для ИИ-художника, поэтому по-английски. Можно писать и по-русски</span>
                        </details>
                        {(a?.url || (a && editable)) && (
                          <div className="char-actions">
                            {a?.url && <Btn small icon={IconUserPlus} onClick={() => toCast(c.id)} title="Сохранить героя для других роликов">В труппу</Btn>}
                            {a && editable && <Btn small icon={IconRefresh} title="Переделает и кадры с этим героем" onClick={act('regen', { kind: 'char', key: c.id }, 'Переделываю героя')}>Заново<span className="tag-price">{usd(sp._char || 0.09)}</span></Btn>}
                          </div>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>
          )}

          {rtab === 'scenes' && <Card title="Сцены" sub={remix ? 'Части по планам оригинала — одна картинка на план' : motion ? 'Поза героя перед движением' : p.format === 'fact' ? 'Текст рассказчика и картинка к нему' : 'Кто что говорит и что видно в кадре'}
            right={dirty && <Btn small kind="primary" icon={IconDeviceFloppy} onClick={saveScript}>Сохранить</Btn>}>
            <Field label="Подпись сверху" hint="Текст вверху на весь ролик. Пусто — без подписи. Меняется бесплатно">
              <input className="input" value={sc.top_text || ''} disabled={!editable} onChange={(e) => upd((d) => { d.top_text = e.target.value })} />
            </Field>
            <div className="scenes">
              {scenes.map((s, i) => {
                const fr = am[`frame:${s.id}`]
                const cl = am[`clip:${s.id}`]
                const trim = p.opts?.trim?.[s.id]
                return (
                  <div key={s.id || `new${i}`} className={`scene ${(cl?.status === 'failed' || fr?.status === 'failed') ? 'bad' : ''}`}>
                    <div className="scene-head">
                      <span className="scene-num">{i + 1}</span>
                      {p.format === 'dialog' || (p.format === 'meme' && chars.length) ? (
                        <select className="input bare sel" value={s.speaker} disabled={!editable} onChange={(e) => upd((d) => { d.scenes[i].speaker = e.target.value })}>
                          <option value="">Без слов</option>
                          {chars.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                        </select>
                      ) : <span className="scene-who">{remix ? `${s.shot}${s.b ? ` · ${(s.b - s.a).toFixed(1)} с` : ''}` : motion ? 'Поза героя' : charName(s.speaker) || '—'}</span>}
                      <SceneStatus fr={fr} cl={cl} />
                      {editable && !locked && scenes.length > 1 && <button className="icon-btn sm danger" onClick={() => removeScene(i)} aria-label="Удалить сцену" title="Удалить сцену"><IconTrash size={16} /></button>}
                    </div>
                    <div className="scene-main">
                      <div className="scene-media">
                        {cl?.url ? (
                          <button className="scene-thumb" onClick={() => setViewer({ type: 'video', url: cl.url })}>
                            {fr?.url && <img src={fr.url} alt="" />}<span className="scene-play"><IconPlayerPlay size={16} /></span>
                          </button>
                        ) : fr?.url ? (
                          <button className="scene-thumb" onClick={() => setViewer({ type: 'img', url: fr.url })}><img src={fr.url} alt="" /></button>
                        ) : (
                          <div className="scene-thumb empty">{fr?.status === 'working' ? <IconLoader2 size={20} className="spin" /> : <IconPhoto size={22} stroke={1.4} />}</div>
                        )}
                        {editable && !locked && scenes.length > 1 && (
                          <div className="scene-move">
                            <button className="icon-btn sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Выше"><IconChevronUp size={16} /></button>
                            <button className="icon-btn sm" disabled={i === scenes.length - 1} onClick={() => move(i, 1)} aria-label="Ниже"><IconChevronDown size={16} /></button>
                          </div>
                        )}
                      </div>
                      <div className="scene-body">
                        {!locked && (s.speaker || p.format !== 'meme') ? (
                          <AutoText className="line" minRows={2} value={s.line} disabled={!editable} placeholder={p.format === 'fact' ? 'Текст рассказчика' : 'Реплика'}
                            onChange={(e) => upd((d) => { d.scenes[i].line = e.target.value })} />
                        ) : (
                          <span className="scene-plain">{remix ? 'Голос из оригинала — герои двигают губами под него' : motion ? 'Герой стоит в позе, с которой начнётся движение' : 'Без слов — смешно за счёт картинки и подписи'}</span>
                        )}
                        {!remix && <details className="scene-more" open={!s.shot}>
                          <summary>Что в кадре <IconChevronDown size={14} /></summary>
                          <textarea className="input small" rows={4} value={s.shot} disabled={!editable} placeholder="Опиши, что видно в кадре" onChange={(e) => upd((d) => { d.scenes[i].shot = e.target.value })} />
                          <input className="input small" value={s.action} disabled={!editable} placeholder="Что происходит, движение" onChange={(e) => upd((d) => { d.scenes[i].action = e.target.value })} />
                          <input className="input small" value={s.camera} disabled={!editable} placeholder="Камера" onChange={(e) => upd((d) => { d.scenes[i].camera = e.target.value })} />
                        </details>}
                      </div>
                    </div>
                    <QaNote fr={fr} cl={cl} />
                    {(fr?.status === 'failed' || cl?.status === 'failed') && (
                      <div className="scene-err"><IconAlertTriangle size={15} /><span>Не получилось: {(cl?.error || fr?.error || '').slice(0, 140)}</span></div>
                    )}
                    {(fr || cl) && editable && (
                      <div className="scene-actions">
                        {s.id && !locked && <Btn small icon={IconMessage2} onClick={() => askScene(s.id)}>Изменить словами</Btn>}
                        {fr && <Btn small icon={IconPhoto} onClick={act('regen', { kind: 'frame', key: s.id }, `Перерисовываю кадр ${i + 1}`)}>Кадр<span className="tag-price">{price(sp[s.id]?.frame)}</span></Btn>}
                        {cl && <Btn small icon={IconMovie} onClick={act('regen', { kind: 'clip', key: s.id }, `Переделываю видео сцены ${i + 1}`)}>{sp[s.id]?.kind === 'kb' ? 'Движение' : 'Видео'}<span className="tag-price">{price(sp[s.id]?.clip)}</span></Btn>}
                        {cl?.url && p.final && <Btn small icon={IconScissors} onClick={() => setTrimOpen((x) => ({ ...x, [s.id]: !x[s.id] }))}>{trim ? `−${(trim[0] + trim[1]).toFixed(1)} с` : 'Обрезать'}</Btn>}
                      </div>
                    )}
                    {trimOpen[s.id] && cl?.url && <Trim sid={s.id} dur={cl.duration} value={trim} onCommit={commitTrim} disabled={!editable} />}
                  </div>
                )
              })}
            </div>
            {editable && !locked && <button className="add-scene" onClick={addScene}><IconPlus size={18} />Добавить сцену</button>}
            {dirty && (
              <div className="save-bar">
                <span className="hint">{p.status === 'done' ? 'Переделаются только изменённые и новые сцены' : 'Есть несохранённые правки'}</span>
                <div className="row-gap">
                  <Btn small onClick={() => { setDraft(JSON.parse(JSON.stringify(p.script))); setDirty(false) }}>Отмена</Btn>
                  <Btn small kind="primary" icon={IconDeviceFloppy} onClick={saveScript}>Сохранить</Btn>
                </div>
              </div>
            )}
          </Card>}
        </div>
      </div>

      <Modal open={!!viewer} onClose={() => setViewer(null)} title={viewer?.type === 'video' ? 'Сцена' : 'Кадр'}>
        {viewer?.type === 'video' ? <video className="viewer" src={viewer.url} controls autoPlay playsInline /> : viewer && <img className="viewer" src={viewer.url} alt="" />}
      </Modal>
      <Modal open={confirmDel} onClose={() => setConfirmDel(false)} title="Удалить ролик?">
        <p className="hint">Файлы ролика удалятся с сервера. Уже опубликованное в соцсетях останется.</p>
        <div className="row-gap end"><Btn onClick={() => setConfirmDel(false)}>Отмена</Btn><Btn kind="danger-solid" icon={IconTrash} onClick={remove}>Удалить</Btn></div>
      </Modal>
      <Modal open={!!sched} onClose={() => setSched(null)} title="Запланировать публикацию">
        {sched && (
          <>
            <Field label="Когда">
              <input className="input" type="datetime-local" value={sched.at} onChange={(e) => setSched({ ...sched, at: e.target.value })} />
            </Field>
            <Field label="Куда">
              <Chips multi value={sched.platforms} onChange={(v) => setSched({ ...sched, platforms: v })} options={PLAT.filter(([k]) => channels?.[k]?.ok).map(([k, l]) => [k, l])} />
            </Field>
            <div className="row-gap end">
              <Btn onClick={() => setSched(null)}>Отмена</Btn>
              <Btn kind="primary" icon={IconCalendarPlus} onClick={async () => {
                try { await post(`/projects/${id}/schedule`, { at: fromLocalInput(sched.at), platforms: sched.platforms }); toast('Запланировано — видно в «Календаре»'); setSched(null); load() } catch (e) { toast(e.message, 'err') }
              }}>Запланировать</Btn>
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}

function canShareFiles() {
  try { return !!(navigator.canShare && navigator.canShare({ files: [new File([''], 'a.mp4', { type: 'video/mp4' })] })) } catch { return false }
}

async function saveVideo(url, name, toast) {
  if (canShareFiles()) {
    try {
      toast('Готовлю видео…')
      const blob = await (await fetch(url)).blob()
      const file = new File([blob], name, { type: 'video/mp4' })
      await navigator.share({ files: [file] })
      return
    } catch (e) {
      if (e && e.name === 'AbortError') return
    }
  }
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
}

function PostCard({ p, reload }) {
  const toast = useToast()
  const [cap, setCap] = useState(p.script.caption || '')
  const [tags, setTags] = useState((p.script.hashtags || []).map((t) => '#' + t).join(' '))
  const [dirty, setDirty] = useState(false)
  useEffect(() => {
    if (!dirty) { setCap(p.script.caption || ''); setTags((p.script.hashtags || []).map((t) => '#' + t).join(' ')) }
  }, [p.script.caption, p.script.hashtags, dirty])
  const save = async () => {
    await post(`/projects/${p.id}/options`, { caption: cap, hashtags: tags.split(/[\s,]+/).filter(Boolean) })
    setDirty(false)
    toast('Подпись сохранена')
    reload()
  }
  return (
    <Card title="Пост">
      <Field label="Текст поста">
        <textarea className="input" rows={3} value={cap} onChange={(e) => { setCap(e.target.value); setDirty(true) }} />
      </Field>
      <Field label="Хэштеги">
        <input className="input" value={tags} onChange={(e) => { setTags(e.target.value); setDirty(true) }} />
      </Field>
      {dirty && <Btn small kind="primary" icon={IconDeviceFloppy} onClick={save}>Сохранить</Btn>}
    </Card>
  )
}

const SUGG = ['Сделай концовку смешнее', 'Короче и динамичнее', 'Добавь неожиданный поворот', 'Убери музыку']

function DirectorCard({ p, id, reload, focus, setFocus, busy, scenes }) {
  const toast = useToast()
  const [text, setText] = useState('')
  const [wait, setWait] = useState(false)
  const logRef = useRef(null)
  const chat = p.chat || []
  const pending = p.pending_edit
  useEffect(() => { if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight }, [chat.length, wait])
  const sceneN = (sid) => scenes.findIndex((s) => s.id === sid) + 1
  const send = async (msg) => {
    const m = (msg ?? text).trim()
    if (!m) return
    setWait(true)
    try { await post(`/projects/${id}/director`, { message: m, scene: focus || '' }); setText(''); await reload() } catch (e) { toast(e.message, 'err') }
    setWait(false)
  }
  const apply = async () => {
    try { await post(`/projects/${id}/director/apply`); toast('Применяю — переделаю только изменённое'); setFocus(null); await reload() } catch (e) { toast(e.message, 'err') }
  }
  const cancel = async () => { await post(`/projects/${id}/director/cancel`); reload() }
  const clear = async () => { await post(`/projects/${id}/director/clear`); setFocus(null); reload() }
  return (
    <Card title="Правки словами" sub="Напиши, что поменять — скажу, что переделаю и сколько это стоит, до запуска"
      right={chat.length > 0 && <button className="link-btn" onClick={clear}>Очистить</button>}>
      <div className="chat">
        {chat.length > 0 && (
          <div className="chat-log" ref={logRef}>
            {chat.map((m, i) => (
              <div key={i} className={`msg ${m.role === 'user' ? 'me' : 'ai'}`}>
                {m.role === 'user' && m.scene && <span className="msg-scene">Сцена {sceneN(m.scene) || '—'}</span>}
                {m.text}
                {m.role === 'assistant' && m.changes?.length > 0 && <ul>{m.changes.map((c, j) => <li key={j}>{c}</li>)}</ul>}
                {m.role === 'assistant' && m.pending && pending && (
                  <div className="msg-foot">
                    <Btn small kind="primary" icon={IconCheck} disabled={busy} onClick={apply}>Применить · {pending.usd > 0 ? usd(pending.usd) : 'бесплатно'}</Btn>
                    <Btn small onClick={cancel}>Не надо</Btn>
                  </div>
                )}
                {m.applied && <div className="msg-foot"><span className="applied">Применено</span></div>}
              </div>
            ))}
            {wait && <div className="msg ai"><IconLoader2 size={14} className="spin" /> Думаю…</div>}
          </div>
        )}
        {chat.length === 0 && (
          <div className="chat-sugg">{SUGG.map((t) => <button key={t} onClick={() => send(t)} disabled={wait || busy}>{t}</button>)}</div>
        )}
        {focus && (
          <div className="ref-chosen">
            <IconMessage2 size={16} /><span>Правка только сцены {sceneN(focus)}</span>
            <button className="icon-btn sm" onClick={() => setFocus(null)} aria-label="Весь ролик"><IconX size={16} /></button>
          </div>
        )}
        <div className="chat-input">
          <AutoText className="input" minRows={1} value={text} disabled={wait || busy} placeholder={focus ? 'Что поменять в этой сцене?' : 'Что поменять в ролике?'}
            onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
          <Btn kind="primary" icon={IconSend} busy={wait} disabled={busy || !text.trim()} onClick={() => send()} title="Отправить" />
        </div>
        {busy && <span className="hint">Ролик генерируется — правки можно будет отправить после</span>}
      </div>
    </Card>
  )
}

function AspectCard({ p, reload }) {
  const toast = useToast()
  const [wait, setWait] = useState('')
  const make = async (ratio) => {
    setWait(ratio)
    try { await post(`/projects/${p.id}/reframe`, { ratio }); await reload() } catch (e) { toast(e.message, 'err') }
    setWait('')
  }
  const items = [['16:9', 'Горизонтальный 16:9', 'YouTube, Telegram'], ['1:1', 'Квадрат 1:1', 'Лента Instagram, VK']]
  return (
    <Card title="Для YouTube и ленты" sub="Тот же ролик горизонтально или квадратом — по краям размытый фон. Бесплатно">
      <div className="asp-list">
        {items.map(([r, l, h]) => (
          <div key={r} className="asp-row">
            <span className="asp-ico"><IconAspectRatio size={20} /></span>
            <span className="asp-txt"><b>{l}</b><span className="hint">{h}</span></span>
            {p.aspects?.[r]
              ? <Btn small icon={IconDownload} onClick={() => saveVideo(p.aspects[r], `kadro_${p.id}_${r.replace(':', 'x')}.mp4`, toast)}>Скачать</Btn>
              : <Btn small icon={IconMagic} busy={wait === r} onClick={() => make(r)}>{wait === r ? 'Делаю…' : 'Сделать'}</Btn>}
          </div>
        ))}
      </div>
    </Card>
  )
}

function SpendCard({ p }) {
  const max = Math.max(...p.spend.map((x) => x.usd), 0.01)
  return (
    <Card title="Куда ушли деньги" sub={`Всего ${usd(p.credits * 0.005 + p.usd)}`}>
      <div className="spend-list">
        {p.spend.map((x) => (
          <div key={x.label} className="spend-row">
            <span className="lbl">{x.label}</span>
            <span className="bar"><i style={{ width: `${Math.max(4, (x.usd / max) * 100)}%` }} /></span>
            <span className="val">{usd(x.usd)}</span>
          </div>
        ))}
      </div>
    </Card>
  )
}

const STAGE_INFO = {
  script: ['Сценарий', 'ИИ пишет 3 варианта шутки, редактор выбирает самый смешной'],
  characters: ['Герои', 'Рисуем каждого героя с 4 сторон — чтобы во всех сценах он был одинаковым'],
  frames: ['Кадры', 'Картинка для каждой сцены. ИИ сам ищет брак до оживления, чтобы не платить за плохое видео'],
  voice: ['Озвучка', ''],
  animate: ['Оживление', 'Картинки превращаются в видео с движением и звуком — самый дорогой шаг'],
  render: ['Склейка', 'Собираем сцены, музыку, звуки, субтитры и логотип в один ролик — бесплатно'],
}
const STAGE_COST = { script: ['Тексты и проверки ИИ'], characters: ['Герои'], frames: ['Кадры'], voice: ['Озвучка'], animate: ['Видео сцен'], render: ['Музыка', 'Звуки'] }

function Stages({ p, am, motion, fixedVoices, logOpen, setLogOpen }) {
  const [open, setOpen] = useState(p.status !== 'done')
  useEffect(() => { if (p.status !== 'done') setOpen(true) }, [p.status])
  const order = ['script', 'characters', 'frames', 'voice', 'animate', 'render']
  const hasChars = (p.script.characters || []).length > 0 && (p.format !== 'meme' || (p.script.scenes || []).length > 1)
  const list = order.filter((k) => (k !== 'voice' || p.format === 'fact' || fixedVoices) && (k !== 'characters' || hasChars || motion))
  const cur = p.status === 'done' ? 99 : order.indexOf(p.stage)
  const cost = (k) => (p.spend || []).filter((x) => STAGE_COST[k].includes(x.label)).reduce((a, x) => a + x.usd, 0)
  const total = p.credits * 0.005 + p.usd
  const text = (k) => {
    if (k === 'voice') return p.format === 'fact' ? 'Рассказчик читает текст — у каждого факта один и тот же голос' : 'У каждого героя свой постоянный голос, губы подстраиваются под речь'
    if (p.format === 'remix') {
      if (k === 'script') return 'Делим оригинал по планам и вырезаем его озвучку — она останется как есть'
      if (k === 'frames') return 'Рисуем каждый план заново: та же комната, ракурс и позы, но новые герои'
      if (k === 'animate') return 'Герои двигают губами и жестикулируют под оригинальный голос'
    }
    if (k === 'animate' && motion) return 'Твой герой повторяет движение из видео-образца'
    if (k === 'animate' && p.fact_mode === 'kenburns') return 'Две главные сцены — настоящее видео, остальные — плавное движение по картинке (бесплатно)'
    if (k === 'script' && motion) return 'ИИ придумывает подпись и текст поста'
    if (k === 'frames' && motion) return 'Рисуем героя в нужной позе — с этой картинки начнётся движение'
    return STAGE_INFO[k][1]
  }
  return (
    <Card title={p.status === 'done' ? 'Как сделан ролик' : 'Что сейчас происходит'} sub={p.status === 'done' ? `Готово · потрачено ${usd(total)}` : p.status === 'review' ? 'Ждёт тебя — без проверки дальше не пойдёт' : p.status === 'failed' ? 'Остановилось — нажми «Продолжить», готовое не переделывается' : 'Можно закрыть страницу — всё продолжится на сервере'}
      right={p.status === 'done' && <button className="link-btn" onClick={() => setOpen(!open)}>{open ? 'Свернуть' : 'Подробнее'}<IconChevronDown size={15} style={{ transform: open ? 'rotate(180deg)' : '' }} /></button>}>
      {p.status !== 'done' && <Bar value={p.progress} tone={p.status === 'failed' ? 'red' : p.status === 'review' ? 'amber' : ''} />}
      {open && (
        <div className="stages">
          {list.map((k) => {
            const i = order.indexOf(k)
            const wait = p.status === 'review' && ((p.review === 'script' && k === 'script') || (p.review === 'frames' && k === 'frames'))
            const st = wait ? 'wait' : i < cur ? 'done' : i === cur ? (p.status === 'failed' ? 'fail' : p.status === 'running' || p.status === 'queued' ? 'cur' : 'todo') : 'todo'
            const c = cost(k)
            return (
              <div key={k} className={`stage ${st}`}>
                <span className="stage-dot">{st === 'done' ? <IconCheck size={13} stroke={3} /> : st === 'cur' ? <IconLoader2 size={14} className="spin" /> : st === 'fail' ? <IconAlertTriangle size={13} /> : st === 'wait' ? '!' : null}</span>
                <div className="stage-body">
                  <div className="stage-top"><b>{STAGE_INFO[k][0]}</b><span className="hint">{st === 'wait' ? 'ждёт тебя' : c > 0.004 ? usd(c) : k === 'render' && st === 'done' ? 'бесплатно' : ''}</span></div>
                  <span className="hint">{text(k)}</span>
                </div>
              </div>
            )
          })}
          <button className="link-btn log-toggle" onClick={() => setLogOpen(!logOpen)}>{logOpen ? 'Скрыть журнал' : 'Подробный журнал'}<IconChevronDown size={15} style={{ transform: logOpen ? 'rotate(180deg)' : '' }} /></button>
          {logOpen && (
            <div className="log-list">
              {p.events.map((e, i) => (
                <div key={i} className={`log ${e.level}`}><span>{new Date(e.ts * 1000).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })}</span>{e.text}</div>
              ))}
              {p.idea && <div className="hint" style={{ marginTop: 10 }}>Идея: {p.idea}</div>}
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
