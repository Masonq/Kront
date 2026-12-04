import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { IconMoodHappy, IconMessages, IconBuildingBank, IconCamera, IconCube, IconBrush, IconBulb, IconSparkles, IconFlame, IconArrowRight, IconCheck, IconUserPlus, IconVideo, IconX, IconTrendingUp, IconUpload, IconWalk, IconMapPin, IconPhotoScan, IconMovie, IconLink, IconDownload, IconAlertTriangle, IconRefresh, IconThumbUp, IconThumbDown, IconMasksTheater } from '@tabler/icons-react'
import { api, get, post, usd, waitJob } from '../api.js'
import { Ava, Btn, Card, Chips, Field, Modal, Seg, Toggle, useToast } from '../ui.jsx'

const FORMATS = [
  ['meme', 'Мем-сцена', 'Одна смешная ситуация и подпись сверху. 8–15 секунд', IconMoodHappy, 'f-meme'],
  ['dialog', 'Мультик-диалог', 'Анекдот в 4–7 сценах, герои говорят голосами', IconMessages, 'f-dialog'],
  ['fact', 'Исторический факт', 'Рассказчик и сцены, только правдивые факты', IconBuildingBank, 'f-fact'],
  ['motion', 'Повтори движение', 'Твой герой повторяет танец или движение из видео', IconWalk, 'f-motion'],
  ['remix', 'Переиграть ролик', 'Та же озвучка и подача, что в чужом ролике, но другие герои', IconMasksTheater, 'f-remix'],
]
const STYLES = [
  ['photo', 'Фотореализм', 'Как в жизни', IconCamera, 's-photo'],
  ['pixar', '3D-мульт', 'В духе Pixar', IconCube, 's-pixar'],
  ['cartoon2d', '2D-мульт', 'Рисованный', IconBrush, 's-2d'],
]
const REF_TAKE = [['lines', 'Тот же диалог дословно'], ['format', 'Подачу и монтаж'], ['humor', 'Механику шутки'], ['caption', 'Подпись сверху'], ['situation', 'Ту же ситуацию по-своему'], ['chars', 'Похожих героев']]
const SCENES = { meme: [1, 1], dialog: [5, 2], fact: [6, 1], motion: [1, 1], remix: [1, 0] }

export default function NewVideo() {
  const nav = useNavigate()
  const toast = useToast()
  const [meta, setMeta] = useState(null)
  const [settings, setSettings] = useState(null)
  const [cast, setCast] = useState([])
  const [music, setMusic] = useState([])
  const [f, setF] = useState({ format: 'dialog', style: 'pixar', lang: 'ru', idea: '', video_model: '', review_script: true, review_frames: false, publish_auto: false, mat: false, rubric: '', cast: [], quality: '', voices: '', music: '', location: '', fact_mode: '', motion_video: '', motion_cover: '', motion_secs: 0, orientation: 'video', look: '' })
  const [ideas, setIdeas] = useState(null)
  const [ideasOpen, setIdeasOpen] = useState(false)
  const [topic, setTopic] = useState('')
  const [useTrends, setUseTrends] = useState(true)
  const [hits, setHits] = useState(null)
  const [src, setSrc] = useState('jokes')
  const [trends, setTrends] = useState([])
  const [refs, setRefs] = useState([])
  const [ref, setRef] = useState(null)
  const [refBusy, setRefBusy] = useState(false)
  const refInput = React.useRef()
  const motionInput = React.useRef()
  const [locs, setLocs] = useState([])
  const [motionBusy, setMotionBusy] = useState(false)
  const [refUrl, setRefUrl] = useState('')
  const [motionUrl, setMotionUrl] = useState('')
  const fromUrl = async (kind, pasted) => {
    const url = (typeof pasted === 'string' ? pasted : kind === 'ref' ? refUrl : motionUrl).trim()
    if (!url) return toast('Вставь ссылку на ролик', 'err')
    if (kind === 'ref' ? refBusy : motionBusy) return
    const setBusy = kind === 'ref' ? setRefBusy : setMotionBusy
    setBusy(true)
    try {
      if (kind === 'ref') {
        const r = await waitJob(post('/refs/url', { url }))
        setRef(r); setRefs((x) => [r, ...x]); setRefUrl('')
        if (r.failed) toast('Видео скачал, но ИИ Kie сейчас сбоит. Нажми «Разобрать заново» через минуту — скачивать снова не нужно', 'err')
      } else {
        const r = await waitJob(post('/motion/url', { url }))
        setF((x) => ({ ...x, motion_video: r.video, motion_cover: r.cover, motion_secs: r.seconds })); setMotionUrl('')
      }
    } catch (x) { toast(x.message, 'err') }
    setBusy(false)
  }
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }))

  useEffect(() => {
    get('/meta').then(setMeta)
    get('/settings').then((s) => {
      setSettings(s)
      setF((x) => ({ ...x, video_model: x.video_model || s.video_model, quality: x.quality || s.default_quality || 'final', voices: x.voices || s.dialog_voices || 'fixed', music: x.music || s.music_default || 'ai', fact_mode: x.fact_mode || s.fact_mode || 'kenburns' }))
    })
    get('/cast').then(setCast).catch(() => {})
    get('/locations').then(setLocs).catch(() => {})
    get('/music').then(setMusic).catch(() => {})
    get('/refs').then(setRefs).catch(() => {})
    get('/trends').then(setTrends).catch(() => {})
  }, [])

  const uploadRef = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setRefBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await waitJob(api('/refs', { method: 'POST', body: fd }))
      setRef(r)
      setRefs((x) => [r, ...x])
      if (r.failed) toast('Видео загружено, но ИИ Kie сейчас сбоит. Нажми «Разобрать заново» через минуту', 'err')
    } catch (x) { toast(x.message, 'err') }
    setRefBusy(false)
  }
  const uploadMotion = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setMotionBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await api('/motion/upload', { method: 'POST', body: fd })
      setF((x) => ({ ...x, motion_video: r.video, motion_cover: r.cover, motion_secs: r.seconds }))
    } catch (x) { toast(x.message, 'err') }
    setMotionBusy(false)
  }
  const delRef = async (r) => {
    try {
      await api(`/refs/${r.id}`, { method: 'DELETE' })
      setRefs((x) => x.filter((i) => i.id !== r.id))
      if (ref?.id === r.id) setRef(null)
      if (f.ref_id === r.id) setF((x) => ({ ...x, ref_id: undefined }))
      toast('Образец удалён')
    } catch (e) { toast(e.message, 'err') }
  }
  const useRef_ = (r) => {
    setF((x) => ({ ...x, ref_id: r.id, format: r.format, style: r.style, idea: '', rubric: '', ref_take: x.ref_take || ['format', 'humor', 'caption'], ref_note: '' }))
    setRef(null)
    toast('Образец выбран — отметь, что из него взять')
  }

  const pickRubric = (k) => {
    if (!k || f.rubric === k) return setF((x) => ({ ...x, rubric: '' }))
    const r = meta.rubrics[k]
    setF((x) => ({ ...x, rubric: k, format: r.format, style: r.style, cast: [] }))
  }

  const draft = f.quality === 'draft'
  const motion = f.format === 'motion'
  const remix = f.format === 'remix'
  const [rprice, setRprice] = useState(null)
  useEffect(() => {
    if (!remix || !f.ref_id) { setRprice(null); return }
    get(`/refs/${f.ref_id}/remix_price?quality=${f.quality}`).then(setRprice).catch(() => setRprice(null))
  }, [remix, f.ref_id, f.quality])
  const est = useMemo(() => {
    if (!meta || !settings) return null
    if (f.format === 'remix') return rprice ? rprice.usd : null
    const img0 = (meta.image_models[settings.image_model] || { credits: 18 }).credits
    if (f.format === 'motion') {
      const secs = Math.min(f.orientation === 'image' ? 10 : 30, f.motion_secs || 10)
      return (img0 * (f.cast.length ? 1 : 2) + secs * 6 + 2) * 0.005
    }
    const [scenes, chars] = SCENES[f.format]
    const img = (meta.image_models[settings.image_model] || { credits: 18 }).credits
    const vm = meta.video_models[draft ? 'veo3_lite' : f.video_model] || { credits: 65 }
    const charsN = f.format === 'meme' ? 0 : Math.max(0, chars - f.cast.length)
    let clip = vm.credits
    if (f.format === 'dialog' && f.voices === 'fixed') clip = (draft ? 3 : 12) * 3.2 + 4
    const music = f.music === 'ai' ? 12 : 0
    const animated = f.format === 'fact' && f.fact_mode === 'kenburns' ? 2 : scenes
    const credits = img * (scenes + charsN) + clip * animated + (f.format === 'fact' ? 12 : 0) + music
    return credits * 0.005 + 0.04
  }, [meta, settings, f.format, f.video_model, f.voices, f.cast, f.music, f.fact_mode, f.orientation, f.motion_secs, draft, rprice])

  const loadIdeas = async () => {
    setIdeasOpen(true)
    setIdeas(null)
    try { setIdeas(await post('/ideas', { source: src, mat: f.mat, format: f.format, style: f.style, lang: f.lang, topic, trends: useTrends, hits: hits ?? refs.slice(0, 5).map((r) => r.id), avoid: (ideas || []).map((i) => i.caption || i.idea) })) } catch (e) { toast(e.message, 'err'); setIdeasOpen(false) }
  }
  const create = async () => {
    if (motion && !f.motion_video) return toast('Загрузи видео с движением', 'err')
    if (remix && !f.ref_id) return toast('Выбери ролик, который переигрываем', 'err')
    if (remix && !f.idea.trim()) return toast('Напиши, кто будет играть', 'err')
    try {
      const r = await post('/projects', f)
      nav(`/p/${r.id}`)
    } catch (e) { toast(e.message, 'err') }
  }
  const myCast = cast.filter((c) => c.style === f.style)
  const toggleCast = (id) => setF((x) => ({ ...x, cast: x.cast.includes(id) ? x.cast.filter((i) => i !== id) : motion ? [id] : [...x.cast, id].slice(0, 3) }))
  const myLocs = locs.filter((l) => l.style === f.style)

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Новый ролик</h1><div className="hint">Выбери, что снимаем и как это выглядит. Дальше всё сделает ИИ, а ты проверишь текст перед тратами</div></div></div>

      <Card title="По образцу" sub="Понравился чужой ролик? Дай файл или ссылку — сделаю свой в той же подаче, но с новой шуткой"
        right={<Btn small icon={IconUpload} busy={refBusy} onClick={() => refInput.current.click()}>{refBusy ? 'Разбираю…' : 'Загрузить'}</Btn>}>
        <input ref={refInput} type="file" accept="video/*" hidden onChange={uploadRef} />
        <UrlRow value={refUrl} onChange={setRefUrl} busy={refBusy} onGo={(u) => fromUrl('ref', u)} />
        {refBusy && <div className="hint busy-hint">Скачиваю и разбираю ролик — обычно до минуты. Можно не ждать на этой странице</div>}
        {f.ref_id && (
          <div className="ref-chosen">
            <IconVideo size={16} /><span>Образец: {refs.find((r) => r.id === f.ref_id)?.summary?.slice(0, 70) || 'выбран'}</span>
            <button className="icon-btn sm" onClick={() => setF((x) => ({ ...x, ref_id: undefined }))} aria-label="Убрать образец"><IconX size={16} /></button>
          </div>
        )}
        {f.ref_id && (
          <div className="ref-take">
            <Field label="Что взять из образца" hint={(f.ref_take || []).includes('lines') ? 'Реплики возьму точно из образца, а отыгрывать будут новые герои своими голосами — выбери ниже, кто' : 'Не отмеченное ИИ придумает заново — копии не будет'}>
              <Chips multi value={f.ref_take || []} onChange={(v) => setF((x) => ({ ...x, ref_take: v, ...(v.includes('lines') && !(x.ref_take || []).includes('lines') ? { format: 'dialog', voices: 'fixed', idea: '' } : {}) }))} options={REF_TAKE} />
            </Field>
            <Field label={(f.ref_take || []).includes('lines') ? 'Кто отыгрывает' : 'Что сделать по-своему'} hint={(f.ref_take || []).includes('lines') ? 'Например: два кота в гараже. Или выбери из вариантов ниже' : 'Необязательно. Например: вместо «Поля чудес» — «Битва экстрасенсов», герой — кот'}>
              <textarea className="input" rows={2} value={f.ref_note || ''} onChange={(e) => setF((x) => ({ ...x, ref_note: e.target.value }))} placeholder="Своя ситуация, герои, место, концовка…" />
            </Field>
            {refs.find((r) => r.id === f.ref_id) && refs.find((r) => r.id === f.ref_id).v !== 3 && (
              <OldRef r={refs.find((r) => r.id === f.ref_id)} onDone={(nr) => setRefs((x) => x.map((i) => (i.id === nr.id ? nr : i)))} />
            )}
            <RefIdeas key={`${f.ref_id}_${refs.find((r) => r.id === f.ref_id)?.v || 0}`} refId={f.ref_id} lang={f.lang} take={f.ref_take} note={f.ref_note} mat={f.mat} value={f.idea} onPick={(t) => set('idea')(t)} />
          </div>
        )}
        {ref && (
          <div className="ref-card">
            {ref.sheet && <img src={ref.sheet} alt="" />}
            <div className="ref-body">
              <b>{ref.summary}</b>
              {ref.why_works && <span className="hint">Почему заходит: {ref.why_works}</span>}
              {ref.duration > 0 && (
                <span className="series-meta">
                  <span className="chip-mini">≈ {Math.round(ref.duration)} с{ref.duration > 62 ? ' → сделаю 60 с' : ''}</span>
                  <span className="chip-mini">{ref.shots > 1 ? `${ref.shots} плана` : 'один план'}</span>
                  <span className="chip-mini">{({ none: 'без речи', dialog: 'диалог', narration: 'рассказчик', voiceover: 'голос за кадром' })[ref.speech] || 'без речи'}</span>
                </span>
              )}
              {ref.structure_ru && <span className="hint">Подача: {ref.structure_ru}</span>}
              {ref.transcript && !ref.transcript.includes('unavailable') && <span className="hint">Что говорят: {ref.transcript.replace(/\[[^\]]*\]\s*/g, '').slice(0, 160)}…</span>}
              {ref.v !== 3 && !ref.failed && <OldRef r={ref} onDone={(nr) => { setRef(nr); setRefs((x) => x.map((i) => (i.id === nr.id ? nr : i))) }} />}
              <span className="hint">{({ meme: 'Мем-сцена', dialog: 'Мультик-диалог', fact: 'Факт' })[ref.format]} · {({ photo: 'Фотореализм', pixar: '3D-мульт', cartoon2d: '2D-мульт' })[ref.style]}</span>
              {ref.failed ? <OldRef r={ref} failed onDone={(nr) => { setRef(nr); setRefs((x) => x.map((i) => (i.id === nr.id ? nr : i))) }} /> : <Btn kind="primary" icon={IconSparkles} onClick={() => useRef_(ref)}>Взять за образец</Btn>}
              <div className="row-gap">
                <Btn small onClick={() => setRef(null)}>Назад к списку</Btn>
                <Btn small kind="ghost danger" icon={IconX} onClick={() => delRef(ref)}>Удалить</Btn>
              </div>
            </div>
          </div>
        )}
        {!ref && refs.length > 0 && (
          <div className="ref-list">
            {refs.slice(0, 8).map((r) => (
              <div key={r.id} className="ref-item">
                <button className={`ref-chip ${f.ref_id === r.id ? 'on' : ''}`} onClick={() => setRef(r)}>
                  {r.sheet && <img src={r.sheet} alt="" />}<span>{r.summary}</span>
                </button>
                <button className="ref-del" onClick={() => delRef(r)} aria-label="Удалить образец" title="Удалить образец"><IconX size={15} stroke={2.4} /></button>
              </div>
            ))}
          </div>
        )}
      </Card>

      {meta && !motion && !remix && (
        <>
          <div className="section-label">Рубрика <span className="sl-hint">необязательно</span></div>
          <div className="rubrics">
            {Object.entries(meta.rubrics).map(([k, r]) => (
              <button key={k} className={`rubric ${f.rubric === k ? 'on' : ''}`} onClick={() => pickRubric(k)}>
                <b>{r.label}</b><span>{r.note}</span>
              </button>
            ))}
          </div>
        </>
      )}

      <div className="section-label">Формат</div>
      <div className="pick3 formats">
        {FORMATS.map(([k, t, d, I, cls]) => (
          <button key={k} className={`pick ${cls} ${f.format === k ? 'on' : ''}`} onClick={() => setF((x) => ({ ...x, format: k, cast: k === 'motion' ? x.cast.slice(0, 1) : x.cast, rubric: x.rubric && meta?.rubrics[x.rubric]?.format !== k ? '' : x.rubric }))}>
            <span className="pick-ico"><I size={24} stroke={1.8} /></span>
            <span className="pick-title">{t}</span>
            <span className="pick-text">{d}</span>
          </button>
        ))}
      </div>

      <div className="section-label">Стиль</div>
      <div className="pick3 styles">
        {STYLES.map(([k, t, d, I, cls]) => (
          <button key={k} className={`pick small ${cls} ${f.style === k ? 'on' : ''}`} onClick={() => setF((x) => ({ ...x, style: k, cast: [] }))}>
            <span className="pick-ico"><I size={22} stroke={1.8} /></span>
            <span className="pick-title">{t}</span>
            <span className="pick-text">{d}</span>
          </button>
        ))}
      </div>

      {remix && (
        <Card title="Какой ролик переигрываем" sub="Голос, реплики, паузы и монтаж останутся как в оригинале — поменяются только герои">
          {refs.filter((r) => !r.failed).length === 0 ? (
            <p className="hint">Сначала добавь ролик выше в «По образцу» — файлом или ссылкой.</p>
          ) : (
            <div className="ref-list">
              {refs.filter((r) => !r.failed).slice(0, 8).map((r) => (
                <div key={r.id} className="ref-item">
                  <button className={`ref-chip ${f.ref_id === r.id ? 'on' : ''}`} onClick={() => setF((x) => ({ ...x, ref_id: r.id, top_text: r.caption_text || '' }))}>
                    {r.sheet && <img src={r.sheet} alt="" />}<span>{r.summary}</span>
                  </button>
                </div>
              ))}
            </div>
          )}
          {f.ref_id && (
            <>
              <Field label="Кто играет" hint="Опиши героев: кто вместо кого. Можно выбрать вариант ниже или героя из труппы">
                <input className="input" value={f.idea} onChange={(e) => set('idea')(e.target.value)} placeholder="Например: капибара в ушанке и капибара-жена в свитере" />
              </Field>
              <Field label="Подпись сверху" hint="Взял из оригинала — можно поменять">
                <input className="input" value={f.top_text || ''} onChange={(e) => set('top_text')(e.target.value)} />
              </Field>
              {rprice && <div className="plan-line">Длина как в оригинале: {rprice.seconds} с · планов: {rprice.shots} · качество {rprice.res}</div>}
              <RefIdeas key={`remix_${f.ref_id}`} refId={f.ref_id} lang={f.lang} take={['lines']} note="" mat={f.mat} value={f.idea}
                onPick={(t) => set('idea')(t.replace(/^[^.]*\.\s*/, '').replace(/\s*Диалог:.*$/, ''))} />
            </>
          )}
        </Card>
      )}

      {motion && (
        <Card title="Видео с движением" sub="Танец или жест 3–30 секунд. Лучше, когда человек виден по пояс или целиком"
          right={<Btn small icon={IconUpload} busy={motionBusy} onClick={() => motionInput.current.click()}>{motionBusy ? 'Загружаю…' : f.motion_video ? 'Заменить' : 'Загрузить'}</Btn>}>
          <input ref={motionInput} type="file" accept="video/*" hidden onChange={uploadMotion} />
          <UrlRow value={motionUrl} onChange={setMotionUrl} busy={motionBusy} onGo={(u) => fromUrl('motion', u)} />
          {motionBusy && <div className="hint busy-hint">Скачиваю видео — обычно 10–30 секунд</div>}
          {f.motion_video ? (
            <div className="motion-src">
              <video src={f.motion_video} poster={f.motion_cover} muted playsInline loop autoPlay />
              <div className="motion-info">
                <b>Образец загружен · {f.motion_secs} с</b>
                <span className="hint">Звук из образца останется в ролике</span>
              </div>
            </div>
          ) : (
            <button className="drop" onClick={() => motionInput.current.click()}><IconMovie size={22} /><span>Выбрать видео из галереи</span></button>
          )}
          <Field label="Длина" hint={f.orientation === 'video' ? 'Герой поворачивается как человек в видео, до 30 секунд' : 'Герой смотрит как на картинке, до 10 секунд'}>
            <Seg value={f.orientation} onChange={set('orientation')} options={[['video', 'Как в видео · до 30 с'], ['image', 'Как на картинке · до 10 с']]} />
          </Field>
          {!f.cast.length && (
            <Field label="Кто повторяет" hint="Или выбери героя из труппы ниже">
              <input className="input" value={f.look} onChange={(e) => set('look')(e.target.value)} placeholder="Например: енот в шляпе и кедах" />
            </Field>
          )}
        </Card>
      )}

      {f.format !== 'fact' && (
        <Card title="Герои из труппы" sub={motion ? (myCast.length ? 'Один герой — повторит движение' : 'В этом стиле пока никого') : myCast.length ? 'До трёх героев — с тем же лицом и голосом' : 'В этом стиле пока никого. Сохраняй удачных героев кнопкой «В труппу»'}
          right={<Link to="/cast" className="link-btn"><IconUserPlus size={16} />Труппа</Link>}>
          {myCast.length > 0 && (
            <div className="cast-pick">
              {myCast.map((c) => (
                <button key={c.id} className={`cast-chip ${f.cast.includes(c.id) ? 'on' : ''}`} onClick={() => toggleCast(c.id)}>
                  <span className="cast-ava">{c.image && <Ava src={c.image} />}{f.cast.includes(c.id) && <span className="cast-ok"><IconCheck size={13} stroke={3} /></span>}</span>
                  <span className="cast-name">{c.name}</span>
                </button>
              ))}
            </div>
          )}
        </Card>
      )}

      {!remix && <Card title="Локация" sub={myLocs.length ? 'Место действия из библиотеки — фон будет тем же' : 'В этом стиле пока нет. Сохраняй удачные места кнопкой «В локации»'}
        right={<Link to="/cast?tab=locations" className="link-btn"><IconMapPin size={16} />Локации</Link>}>
        {myLocs.length > 0 && (
          <div className="loc-pick">
            <button className={`loc-chip none ${!f.location ? 'on' : ''}`} onClick={() => set('location')('')}><span>Придумает ИИ</span></button>
            {myLocs.map((l) => (
              <button key={l.id} className={`loc-chip ${f.location === l.id ? 'on' : ''}`} onClick={() => set('location')(f.location === l.id ? '' : l.id)}>
                <img src={l.image} alt="" /><span>{l.name}</span>
              </button>
            ))}
          </div>
        )}
      </Card>}

      {!remix && <Card>
        <Field label="Язык">
          <Seg value={f.lang} onChange={set('lang')} options={[['ru', 'Русский'], ['en', 'English']]} />
        </Field>
        <Field label={motion ? 'О чём ролик' : 'Идея'} hint={motion ? 'Для подписи сверху и текста поста. Можно оставить пустым' : 'Можно оставить пустым — ИИ придумает сам. Или вставь анекдот целиком.'}
          right={motion ? null : <button className="link-btn" onClick={() => (ideas ? setIdeasOpen(true) : loadIdeas())}><IconBulb size={16} />Подобрать идеи</button>}>
          <textarea className="input" rows={motion ? 2 : 4} value={f.idea} onChange={(e) => set('idea')(e.target.value)}
            placeholder={motion ? 'Например: когда включили твой трек на свадьбе' : f.format === 'fact' ? 'Например: почему Наполеона считали низким' : f.format === 'meme' ? 'Например: медвежонок — глава семьи за ужином' : 'Например: пчела просит пчеловода воткнуть фумигатор'} />
        </Field>
      </Card>}

      {!motion && <Card title="Качество и звук" sub="Всё, кроме качества, можно поменять потом бесплатно">
        {f.format === 'fact' && (
          <Field label="Как оживлять сцены" hint={f.fact_mode === 'kenburns' ? 'Плавные наезды и панорамы по кадрам, настоящее видео — только для 2 главных сцен. В 3–4 раза дешевле' : 'Каждая сцена — настоящее видео Veo'}>
            <Seg value={f.fact_mode} onChange={set('fact_mode')} options={[['kenburns', 'Картинки с движением'], ['veo', 'Всё видео']]} />
          </Field>
        )}
        <Field label="Качество" hint={draft ? 'Вдвое дешевле, видео попроще. Понравится — одной кнопкой переделаешь в хорошем качестве, картинки и текст останутся' : 'Сразу хорошее качество'}>
          <Seg value={f.quality} onChange={set('quality')} options={[['draft', 'Черновик — дёшево'], ['final', 'Сразу финал']]} />
        </Field>
        {f.format === 'dialog' && !remix && (
          <Field label="Голоса героев" hint={f.voices === 'fixed' ? 'У каждого героя свой голос во всех сценах, губы двигаются под речь. Дешевле' : 'ИИ сам озвучивает каждую сцену — больше движения, но голос героя может меняться от сцены к сцене'}>
            <Seg value={f.voices} onChange={set('voices')} options={[['fixed', 'Свои голоса'], ['veo', 'Озвучка ИИ-видео']]} />
          </Field>
        )}
        <Field label="Музыка" hint="Когда герои говорят, музыка сама становится тише">
          <select className="input" value={f.music} onChange={(e) => set('music')(e.target.value)}>
            <option value="ai">ИИ-трек под настроение · $0.06</option>
            {music.map((m) => <option key={m.id} value={`lib:${m.id}`}>Моя библиотека: {m.name}</option>)}
            <option value="off">Без музыки</option>
          </select>
        </Field>
      </Card>}

      {!draft && !motion && !remix && (
        <Card title="Чем оживлять" sub={f.format === 'dialog' && f.voices === 'fixed' ? 'Чем оживляем сцены без реплик. Говорящие сцены делаются отдельно, со своими голосами' : 'Чем картинки превращаются в видео. Дороже — красивее'}>
          <div className="models">
            {meta && Object.entries(meta.video_models).map(([k, m]) => (
              <button key={k} className={`model ${f.video_model === k ? 'on' : ''}`} onClick={() => set('video_model')(k)}>
                <span className="model-top"><b>{m.label}</b><span className="price">≈ {usd(m.credits * 0.005)} / сцена</span></span>
                <span className="hint">{m.note}</span>
              </button>
            ))}
          </div>
        </Card>
      )}

      <Card title="Как делать" sub="Где остановиться и показать тебе">
        {!motion && !remix && <Toggle value={f.review_script} onChange={set('review_script')} label="Показать текст перед тем, как рисовать" hint="Поправишь реплики, пока потрачены только центы" />}
        <Toggle value={f.review_frames} onChange={set('review_frames')} label="Показать картинки перед оживлением" hint={motion ? 'Посмотришь позу героя до оживления' : 'ИИ и так ищет брак, но можно посмотреть самому — видео дороже картинок'} />
        <Toggle value={f.publish_auto} onChange={set('publish_auto')} label="Сразу выложить, когда будет готов" hint="Во все подключённые каналы" />
        {!motion && !remix && (
          <Field label="Мат" hint={f.mat === 'must' ? 'Герои ругаются как в жизни, особенно в панчлайне. В диалогах будут свои голоса героев — ИИ-видео часто отказывается озвучивать мат. Соцсети могут урезать охват' : f.mat ? 'Только если усиливает шутку. Соцсети могут урезать охват' : 'Чисто — максимальный охват'}>
            <Seg value={f.mat === 'must' ? 'must' : f.mat ? 'ok' : 'no'} onChange={(v) => setF((x) => ({ ...x, mat: v === 'must' ? 'must' : v === 'ok', voices: v === 'must' ? 'fixed' : x.voices }))} options={[['no', 'Без мата'], ['ok', 'Можно'], ['must', 'Нужен мат']]} />
          </Field>
        )}
      </Card>

      <div className="create-bar">
        <div>
          <div className="hint">Примерная цена</div>
          <div className="price-big">{est == null ? '…' : `≈ ${usd(est)}`}</div>
        </div>
        <Btn kind="primary" icon={IconSparkles} onClick={create}>Создать ролик</Btn>
      </div>

      <Modal open={ideasOpen} onClose={() => setIdeasOpen(false)} title="Идеи для ролика">
        <div className="src-seg"><Seg value={src} onChange={(v) => { setSrc(v); setIdeas([]) }} options={[['jokes', 'Анекдоты дня'], ['new', 'Придумать новое']]} /></div>
        <p className="hint src-hint">{src === 'jokes' ? 'Берём лучшие анекдоты дня — над ними уже смеялись тысячи людей — и превращаем в сценку с диалогом и смешными героями' : 'ИИ придумывает свои шутки по теме, трендам и твоим хитам'}</p>
        {src === 'jokes' && <Btn kind="primary" wide icon={IconSparkles} onClick={loadIdeas}>{ideas?.length ? 'Ещё анекдоты' : 'Подобрать анекдоты'}</Btn>}
        {src === 'new' && <div className="ideas-top">
          <input className="input" placeholder="Тема, например: кошки" value={topic} onChange={(e) => setTopic(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && loadIdeas()} />
          <Btn kind="primary" icon={IconSparkles} onClick={loadIdeas}>{ideas?.length ? 'Ещё' : 'Придумать'}</Btn>
        </div>}
        {src === 'new' && refs.length > 0 && (
          <div className="trend-row">
            <div className="hits-head"><b>По моим хитам</b><span className="hint">Ролики, которые ты дал как образец. Половина идей будет в их подаче</span></div>
            <div className="trend-chips">
              {refs.slice(0, 8).map((r) => {
                const sel = (hits ?? refs.slice(0, 5).map((x) => x.id)).includes(r.id)
                return (
                  <button key={r.id} className={`hit-chip ${sel ? 'on' : ''}`} onClick={() => setHits((h) => { const cur = h ?? refs.slice(0, 5).map((x) => x.id); return sel ? cur.filter((x) => x !== r.id) : [...cur, r.id].slice(0, 5) })}>
                    {r.sheet && <img src={r.sheet} alt="" />}<span>{(r.summary || '').slice(0, 50)}</span>
                  </button>
                )
              })}
            </div>
          </div>
        )}
        {src === 'new' && <div className="trend-row">
          <Toggle value={useTrends} onChange={setUseTrends} label="Учитывать, что сейчас в ходу" hint="Популярное на Пикабу, свежие мемы, праздники и «в этот день в истории». Политику и трагедии не берём" />
          {useTrends && trends.length > 0 && (
            <div className="trend-chips">
              {trends.slice(0, 12).map((t, i) => (
                <button key={i} className="trend-chip" onClick={() => setTopic(t.text)} title={t.src}><span className="trend-src">{t.src.startsWith('В этот день') ? 'история' : t.src.toLowerCase()}</span>{t.text.length > 48 ? t.text.slice(0, 48) + '…' : t.text}</button>
              ))}
            </div>
          )}
        </div>}
        {ideas === null && <div className="ideas-loading"><div className="skel" /><div className="skel" /><div className="skel" /></div>}
        {ideas && (
          <div className="ideas">
            {ideas.filter((i) => !i._hidden).map((i, n) => (
              <div key={n} role="button" tabIndex={0} className="idea" onClick={() => { setF((x) => ({ ...x, idea: ideaText(i), format: i.format || x.format, style: i.style || x.style })); setIdeasOpen(false) }}>
                <span className={`score ${i.score >= 8 ? 'hot' : ''}`}>{i.score >= 8 && <IconFlame size={13} />}{i.score}</span>
                <span className="idea-body">
                  {i.caption && <b className="idea-cap">{i.caption}</b>}
                  <span>{i.idea}</span>
                  {(i.lines || []).length > 0 && <span className="idea-lines">{i.lines.map((l, k) => <span key={k}><b>{l.who}:</b> {l.text}</span>)}</span>}
                  <span className="hint">{({ meme: 'Мем', dialog: 'Диалог', fact: 'Факт' })[i.format] || ''} · {i.why}</span>
                </span>
                <Votes item={i} onHide={() => setIdeas((x) => x.map((y) => (y === i ? { ...y, _hidden: true } : y)))} />
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  )
}

function ideaText(i) {
  return [i.caption ? `${i.caption}.` : '', i.idea, (i.lines || []).length ? 'Диалог: ' + i.lines.map((l) => `${l.who}: ${l.text}`).join(' / ') : ''].filter(Boolean).join(' ')
}

function UrlRow({ value, onChange, busy, onGo }) {
  return (
    <div className="url-row">
      <span className="url-ico"><IconLink size={18} /></span>
      <input className="input" inputMode="url" value={value} disabled={busy} placeholder="Вставь ссылку на ролик"
        onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && onGo(value)}
        onPaste={(e) => {
          const t = (e.clipboardData.getData('text') || '').trim()
          if (/^https?:\/\//.test(t) && !value.trim()) { e.preventDefault(); onChange(t); onGo(t) }
        }} />
      <Btn small kind="primary" icon={IconDownload} busy={busy} disabled={!value.trim()} onClick={() => onGo(value)}>Взять</Btn>
    </div>
  )
}

function OldRef({ r, onDone, failed }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try { const nr = await waitJob(post(`/refs/${r.id}/reanalyze`)); onDone(nr); toast(nr.failed ? 'Kie всё ещё сбоит — попробуй чуть позже' : 'Разобрал заново', nr.failed ? 'err' : undefined) } catch (e) { toast(e.message, 'err') }
    setBusy(false)
  }
  return (
    <div className="qa-note old-ref">
      <IconAlertTriangle size={14} />
      <span>{failed ? 'Видео сохранено, но ИИ не смог его разобрать — у Kie был сбой. Попробуй ещё раз.' : 'Этот образец разобран старой версией — речь и диалог могли не распознаться, поэтому идеи выходят без реплик.'}</span>
      <Btn small kind="primary" icon={IconRefresh} busy={busy} onClick={go}>{busy ? 'Разбираю…' : 'Разобрать заново'}</Btn>
    </div>
  )
}

function RefIdeas({ refId, lang, take, note, mat, value, onPick }) {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = async (more) => {
    setBusy(true)
    try {
      const r = await post(`/refs/${refId}/ideas`, { lang, take, note, mat, avoid: more ? (items || []).map((i) => i.caption || i.idea) : [] })
      setItems((x) => (more ? [...(x || []), ...r] : r))
    } catch (e) { toast(e.message, 'err') }
    setBusy(false)
  }
  useEffect(() => { load(false) }, [refId, (take || []).includes('lines')])
  const text = (i) => [i.caption ? `${i.caption}.` : '', i.idea, (i.lines || []).length ? 'Диалог: ' + i.lines.map((l) => `${l.who}: ${l.text}`).join(' / ') : ''].filter(Boolean).join(' ')
  return (
    <div className="ref-ideas">
      <div className="ref-ideas-head">
        <div><b>{(take || []).includes('lines') ? 'Кто будет отыгрывать' : 'Идеи в этой подаче'}</b><span className="hint">Нажми на понравившуюся — она станет идеей ролика</span></div>
      </div>
      {items === null ? (
        <div className="ideas-loading"><div className="skel" /><div className="skel" /><div className="skel" /></div>
      ) : (
        <div className="ideas">
          {items.map((i, n) => {
            const on = value === text(i)
            return (
              <div key={n} role="button" tabIndex={0} className={`idea ${on ? 'on' : ''}`} onClick={() => onPick(on ? '' : text(i))}>
                <span className={`score ${i.score >= 8 ? 'hot' : ''}`}>{i.score >= 8 && <IconFlame size={13} />}{i.score}</span>
                <span className="idea-body">
                  {i.caption && <b className="idea-cap">{i.caption}</b>}
                  <span>{i.idea}</span>
                  {(i.lines || []).length > 0 && (
                    <span className="idea-lines">{i.lines.map((l, k) => <span key={k}><b>{l.who}:</b> {l.text}</span>)}</span>
                  )}
                  {i.why && <span className="hint">{i.why}</span>}
                </span>
                {on ? <span className="idea-on"><IconCheck size={14} stroke={3} /></span> : <Votes item={i} onHide={() => setItems((x) => x.filter((y) => y !== i))} />}
              </div>
            )
          })}
        </div>
      )}
      <div className="row-gap">
        <Btn small icon={IconSparkles} busy={busy} onClick={() => load(true)}>Ещё идеи</Btn>
        {items && <Btn small onClick={() => load(false)} disabled={busy}>Заново с учётом пожеланий</Btn>}
      </div>
    </div>
  )
}

function Votes({ item, onHide }) {
  const toast = useToast()
  const [v, setV] = useState(0)
  const send = async (e, vote) => {
    e.stopPropagation()
    try {
      await post('/humor', { text: ideaText(item), vote })
      setV(vote)
      if (vote < 0) { toast('Понял — такое больше не предлагаю'); onHide && onHide() } else toast('Запомнил — буду писать в таком духе')
    } catch (x) { toast(x.message, 'err') }
  }
  return (
    <span className="votes" onClick={(e) => e.stopPropagation()}>
      <button className={`vote ${v > 0 ? 'on' : ''}`} onClick={(e) => send(e, 1)} aria-label="Смешно"><IconThumbUp size={17} /></button>
      <button className="vote" onClick={(e) => send(e, -1)} aria-label="Не смешно"><IconThumbDown size={17} /></button>
    </span>
  )
}
