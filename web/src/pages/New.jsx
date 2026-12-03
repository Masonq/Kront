import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { IconMoodHappy, IconMessages, IconBuildingBank, IconCamera, IconCube, IconBrush, IconBulb, IconSparkles, IconFlame, IconArrowRight, IconCheck, IconUserPlus, IconVideo, IconX, IconTrendingUp, IconUpload } from '@tabler/icons-react'
import { api, get, post, usd } from '../api.js'
import { Btn, Card, Field, Modal, Seg, Toggle, useToast } from '../ui.jsx'

const FORMATS = [
  ['meme', 'Мем-сцена', 'Одна смешная ситуация и подпись сверху. 8–15 секунд', IconMoodHappy, 'f-meme'],
  ['dialog', 'Мультик-диалог', 'Анекдот в 4–7 сценах, герои говорят голосами', IconMessages, 'f-dialog'],
  ['fact', 'Исторический факт', 'Рассказчик и сцены, только правдивые факты', IconBuildingBank, 'f-fact'],
]
const STYLES = [
  ['photo', 'Фотореализм', 'Как в жизни', IconCamera, 's-photo'],
  ['pixar', '3D-мульт', 'В духе Pixar', IconCube, 's-pixar'],
  ['cartoon2d', '2D-мульт', 'Рисованный', IconBrush, 's-2d'],
]
const SCENES = { meme: [1, 1], dialog: [5, 2], fact: [6, 1] }

export default function NewVideo() {
  const nav = useNavigate()
  const toast = useToast()
  const [meta, setMeta] = useState(null)
  const [settings, setSettings] = useState(null)
  const [cast, setCast] = useState([])
  const [music, setMusic] = useState([])
  const [f, setF] = useState({ format: 'dialog', style: 'pixar', lang: 'ru', idea: '', video_model: '', review_script: true, review_frames: false, publish_auto: false, mat: false, rubric: '', cast: [], quality: '', voices: '', music: '' })
  const [ideas, setIdeas] = useState(null)
  const [ideasOpen, setIdeasOpen] = useState(false)
  const [topic, setTopic] = useState('')
  const [useTrends, setUseTrends] = useState(true)
  const [trends, setTrends] = useState([])
  const [refs, setRefs] = useState([])
  const [ref, setRef] = useState(null)
  const [refBusy, setRefBusy] = useState(false)
  const refInput = React.useRef()
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }))

  useEffect(() => {
    get('/meta').then(setMeta)
    get('/settings').then((s) => {
      setSettings(s)
      setF((x) => ({ ...x, video_model: x.video_model || s.video_model, quality: x.quality || s.default_quality || 'final', voices: x.voices || s.dialog_voices || 'fixed', music: x.music || s.music_default || 'ai' }))
    })
    get('/cast').then(setCast).catch(() => {})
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
      const r = await api('/refs', { method: 'POST', body: fd })
      setRef(r)
      setRefs((x) => [r, ...x])
    } catch (x) { toast(x.message, 'err') }
    setRefBusy(false)
  }
  const useRef_ = (r) => {
    setF((x) => ({ ...x, ref_id: r.id, format: r.format, style: r.style, idea: x.idea || r.idea || '', rubric: '' }))
    setRef(null)
    toast('Образец выбран — ролик будет в этом формате')
  }

  const pickRubric = (k) => {
    if (!k || f.rubric === k) return setF((x) => ({ ...x, rubric: '' }))
    const r = meta.rubrics[k]
    setF((x) => ({ ...x, rubric: k, format: r.format, style: r.style, cast: [] }))
  }

  const draft = f.quality === 'draft'
  const est = useMemo(() => {
    if (!meta || !settings) return null
    const [scenes, chars] = SCENES[f.format]
    const img = (meta.image_models[settings.image_model] || { credits: 18 }).credits
    const vm = meta.video_models[draft ? 'veo3_lite' : f.video_model] || { credits: 65 }
    const charsN = f.format === 'meme' ? 0 : Math.max(0, chars - f.cast.length)
    let clip = vm.credits
    if (f.format === 'dialog' && f.voices === 'fixed') clip = (draft ? 3 : 12) * 3.2 + 4
    const music = f.music === 'ai' ? 12 : 0
    const credits = img * (scenes + charsN) + clip * scenes + (f.format === 'fact' ? 12 : 0) + music
    return credits * 0.005 + 0.04
  }, [meta, settings, f.format, f.video_model, f.voices, f.cast, f.music, draft])

  const loadIdeas = async () => {
    setIdeasOpen(true)
    setIdeas(null)
    try { setIdeas(await post('/ideas', { format: f.format, style: f.style, lang: f.lang, topic, trends: useTrends })) } catch (e) { toast(e.message, 'err'); setIdeasOpen(false) }
  }
  const create = async () => {
    try {
      const r = await post('/projects', f)
      nav(`/p/${r.id}`)
    } catch (e) { toast(e.message, 'err') }
  }
  const myCast = cast.filter((c) => c.style === f.style)
  const toggleCast = (id) => setF((x) => ({ ...x, cast: x.cast.includes(id) ? x.cast.filter((i) => i !== id) : [...x.cast, id].slice(0, 3) }))

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Новый ролик</h1><div className="hint">Выбери формат и стиль — остальное сделает студия</div></div></div>

      <Card title="По образцу" sub="Загрузи чужой ролик — сделаю свой в том же формате, но с новой шуткой"
        right={<Btn small icon={IconUpload} busy={refBusy} onClick={() => refInput.current.click()}>{refBusy ? 'Разбираю…' : 'Загрузить'}</Btn>}>
        <input ref={refInput} type="file" accept="video/*" hidden onChange={uploadRef} />
        {f.ref_id && (
          <div className="ref-chosen">
            <IconVideo size={16} /><span>Образец: {refs.find((r) => r.id === f.ref_id)?.summary?.slice(0, 70) || 'выбран'}</span>
            <button className="icon-btn sm" onClick={() => setF((x) => ({ ...x, ref_id: undefined }))} aria-label="Убрать образец"><IconX size={16} /></button>
          </div>
        )}
        {ref && (
          <div className="ref-card">
            {ref.sheet && <img src={ref.sheet} alt="" />}
            <div className="ref-body">
              <b>{ref.summary}</b>
              {ref.why_works && <span className="hint">Почему заходит: {ref.why_works}</span>}
              <span className="hint">{({ meme: 'Мем-сцена', dialog: 'Мультик-диалог', fact: 'Факт' })[ref.format]} · {({ photo: 'Фотореализм', pixar: '3D-мульт', cartoon2d: '2D-мульт' })[ref.style]}</span>
              <Btn kind="primary" icon={IconSparkles} onClick={() => useRef_(ref)}>Сделать по этому образцу</Btn>
            </div>
          </div>
        )}
        {!ref && refs.length > 0 && (
          <div className="ref-list">
            {refs.slice(0, 6).map((r) => (
              <button key={r.id} className={`ref-chip ${f.ref_id === r.id ? 'on' : ''}`} onClick={() => setRef(r)}>
                {r.sheet && <img src={r.sheet} alt="" />}<span>{r.summary?.slice(0, 60)}</span>
              </button>
            ))}
          </div>
        )}
      </Card>

      {meta && (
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
      <div className="pick3">
        {FORMATS.map(([k, t, d, I, cls]) => (
          <button key={k} className={`pick ${cls} ${f.format === k ? 'on' : ''}`} onClick={() => setF((x) => ({ ...x, format: k, rubric: x.rubric && meta?.rubrics[x.rubric]?.format !== k ? '' : x.rubric }))}>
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

      {f.format !== 'fact' && (
        <Card title="Герои из труппы" sub={myCast.length ? 'До трёх героев — с тем же лицом и голосом' : 'В этом стиле пока никого. Сохраняй удачных героев кнопкой «В труппу»'}
          right={<Link to="/cast" className="link-btn"><IconUserPlus size={16} />Труппа</Link>}>
          {myCast.length > 0 && (
            <div className="cast-pick">
              {myCast.map((c) => (
                <button key={c.id} className={`cast-chip ${f.cast.includes(c.id) ? 'on' : ''}`} onClick={() => toggleCast(c.id)}>
                  <span className="cast-ava">{c.image && <img src={c.image} alt="" />}{f.cast.includes(c.id) && <span className="cast-ok"><IconCheck size={13} stroke={3} /></span>}</span>
                  <span className="cast-name">{c.name}</span>
                </button>
              ))}
            </div>
          )}
        </Card>
      )}

      <Card>
        <Field label="Язык">
          <Seg value={f.lang} onChange={set('lang')} options={[['ru', 'Русский'], ['en', 'English']]} />
        </Field>
        <Field label="Идея" hint="Можно оставить пустым — ИИ придумает сам. Или вставь анекдот целиком."
          right={<button className="link-btn" onClick={() => (ideas ? setIdeasOpen(true) : loadIdeas())}><IconBulb size={16} />Подобрать идеи</button>}>
          <textarea className="input" rows={4} value={f.idea} onChange={(e) => set('idea')(e.target.value)}
            placeholder={f.format === 'fact' ? 'Например: почему Наполеона считали низким' : f.format === 'meme' ? 'Например: медвежонок — глава семьи за ужином' : 'Например: пчела просит пчеловода воткнуть фумигатор'} />
        </Field>
      </Card>

      <Card title="Качество и звук">
        <Field label="Качество" hint={draft ? 'Veo Lite 720p — примерно вдвое дешевле. Понравится — одной кнопкой переделаешь видео в хорошем качестве, кадры останутся' : 'Сразу финальное качество'}>
          <Seg value={f.quality} onChange={set('quality')} options={[['draft', 'Черновик — дёшево'], ['final', 'Сразу финал']]} />
        </Field>
        {f.format === 'dialog' && (
          <Field label="Голоса героев" hint={f.voices === 'fixed' ? 'У каждого героя свой постоянный голос, губы подгоняются под речь. Дешевле Veo' : 'Голос придумывает Veo в каждой сцене — больше движения, но голос может меняться'}>
            <Seg value={f.voices} onChange={set('voices')} options={[['fixed', 'Постоянные'], ['veo', 'Голоса Veo']]} />
          </Field>
        )}
        <Field label="Музыка" hint="Под речью музыка автоматически тише. Выключить можно потом бесплатно">
          <select className="input" value={f.music} onChange={(e) => set('music')(e.target.value)}>
            <option value="ai">ИИ-трек под настроение · $0.06</option>
            {music.map((m) => <option key={m.id} value={`lib:${m.id}`}>Моя библиотека: {m.name}</option>)}
            <option value="off">Без музыки</option>
          </select>
        </Field>
      </Card>

      {!draft && (
        <Card title="Модель видео" sub={f.format === 'dialog' && f.voices === 'fixed' ? 'Для сцен без реплик — говорящие сцены делает модель липсинка' : 'Можно менять для каждого ролика'}>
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

      <Card title="Как делать">
        <Toggle value={f.review_script} onChange={set('review_script')} label="Показать сценарий перед генерацией" hint="Поправишь реплики до трат на картинки и видео" />
        <Toggle value={f.review_frames} onChange={set('review_frames')} label="Проверить кадры перед оживлением" hint="ИИ и так проверяет каждый кадр, но можно посмотреть и самому" />
        <Toggle value={f.publish_auto} onChange={set('publish_auto')} label="Сразу опубликовать, когда будет готов" hint="Во все подключённые каналы" />
        <Toggle value={f.mat} onChange={set('mat')} label="Можно мат" hint="Соцсети могут урезать охват" />
      </Card>

      <div className="create-bar">
        <div>
          <div className="hint">Примерная цена</div>
          <div className="price-big">{est == null ? '…' : `≈ ${usd(est)}`}</div>
        </div>
        <Btn kind="primary" icon={IconSparkles} onClick={create}>Создать ролик</Btn>
      </div>

      <Modal open={ideasOpen} onClose={() => setIdeasOpen(false)} title="Идеи для ролика">
        <div className="ideas-top">
          <input className="input" placeholder="Тема, например: кошки" value={topic} onChange={(e) => setTopic(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && loadIdeas()} />
          <Btn kind="primary" icon={IconSparkles} onClick={loadIdeas}>{ideas ? 'Ещё' : 'Придумать'}</Btn>
        </div>
        <div className="trend-row">
          <Toggle value={useTrends} onChange={setUseTrends} label="Учитывать тренды" hint="Свежие темы дня, праздники и «в этот день в истории»" />
          {useTrends && trends.length > 0 && (
            <div className="trend-chips">
              {trends.slice(0, 12).map((t, i) => (
                <button key={i} className="trend-chip" onClick={() => setTopic(t.text)} title={t.src}><IconTrendingUp size={13} />{t.text.length > 48 ? t.text.slice(0, 48) + '…' : t.text}</button>
              ))}
            </div>
          )}
        </div>
        {ideas === null && <div className="ideas-loading"><div className="skel" /><div className="skel" /><div className="skel" /></div>}
        {ideas && (
          <div className="ideas">
            {ideas.map((i, n) => (
              <button key={n} className="idea" onClick={() => { setF((x) => ({ ...x, idea: i.idea, format: i.format || x.format, style: i.style || x.style })); setIdeasOpen(false) }}>
                <span className={`score ${i.score >= 8 ? 'hot' : ''}`}>{i.score >= 8 && <IconFlame size={13} />}{i.score}</span>
                <span className="idea-body">
                  <span>{i.idea}</span>
                  <span className="hint">{({ meme: 'Мем', dialog: 'Диалог', fact: 'Факт' })[i.format] || ''} · {i.why}</span>
                </span>
                <IconArrowRight size={18} className="idea-go" />
              </button>
            ))}
          </div>
        )}
      </Modal>
    </div>
  )
}
