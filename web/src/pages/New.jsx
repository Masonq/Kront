import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconMoodHappy, IconMessages, IconBuildingBank, IconCamera, IconCube, IconBrush, IconBulb, IconSparkles, IconFlame, IconArrowRight } from '@tabler/icons-react'
import { get, post, usd } from '../api.js'
import { Btn, Card, Field, Modal, Seg, Toggle, useToast } from '../ui.jsx'

const FORMATS = [
  ['meme', 'Мем-сцена', 'Одна смешная ситуация и подпись сверху. 8–15 секунд', IconMoodHappy, 'f-meme'],
  ['dialog', 'Мультик-диалог', 'Анекдот в 4–7 сценах, герои говорят голосами', IconMessages, 'f-dialog'],
  ['fact', 'Исторический факт', 'Рассказчик и сцены, только правдивые факты', IconBuildingBank, 'f-fact'],
]
const STYLES = [
  ['photo', 'Фотореализм', 'Как настоящее видео', IconCamera, 's-photo'],
  ['pixar', '3D-мультфильм', 'В духе Pixar', IconCube, 's-pixar'],
  ['cartoon2d', '2D-мультик', 'Рисованный, с контуром', IconBrush, 's-2d'],
]
const SCENES = { meme: [1, 1], dialog: [5, 2], fact: [6, 1] }

export default function NewVideo() {
  const nav = useNavigate()
  const toast = useToast()
  const [meta, setMeta] = useState(null)
  const [settings, setSettings] = useState(null)
  const [f, setF] = useState({ format: 'dialog', style: 'pixar', lang: 'ru', idea: '', video_model: '', review_script: true, review_frames: false, publish_auto: false, mat: false })
  const [ideas, setIdeas] = useState(null)
  const [ideasOpen, setIdeasOpen] = useState(false)
  const [topic, setTopic] = useState('')
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }))

  useEffect(() => {
    get('/meta').then(setMeta)
    get('/settings').then((s) => { setSettings(s); setF((x) => ({ ...x, video_model: x.video_model || s.video_model })) })
  }, [])

  const est = useMemo(() => {
    if (!meta || !settings) return null
    const [scenes, chars] = SCENES[f.format]
    const img = (meta.image_models[settings.image_model] || { credits: 18 }).credits
    const vm = meta.video_models[f.video_model] || { credits: 65 }
    const charsN = f.format === 'meme' ? 0 : chars
    const credits = img * (scenes + charsN) + vm.credits * scenes + (f.format === 'fact' ? 12 : 0)
    return credits * 0.005 + 0.03
  }, [meta, settings, f.format, f.video_model])

  const loadIdeas = async () => {
    setIdeasOpen(true)
    setIdeas(null)
    try {
      setIdeas(await post('/ideas', { format: f.format, style: f.style, lang: f.lang, topic }))
    } catch (e) { toast(e.message, 'err'); setIdeasOpen(false) }
  }

  const create = async () => {
    try {
      const r = await post('/projects', f)
      nav(`/p/${r.id}`)
    } catch (e) { toast(e.message, 'err') }
  }

  const speechOk = !meta || !f.video_model || meta.video_models[f.video_model]?.speech || f.format !== 'dialog'

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Новый ролик</h1><div className="hint">Выбери формат и стиль — остальное сделает студия</div></div></div>

      <div className="section-label">Формат</div>
      <div className="pick3">
        {FORMATS.map(([k, t, d, I, cls]) => (
          <button key={k} className={`pick ${cls} ${f.format === k ? 'on' : ''}`} onClick={() => set('format')(k)}>
            <span className="pick-ico"><I size={24} stroke={1.8} /></span>
            <span className="pick-title">{t}</span>
            <span className="pick-text">{d}</span>
          </button>
        ))}
      </div>

      <div className="section-label">Стиль</div>
      <div className="pick3 styles">
        {STYLES.map(([k, t, d, I, cls]) => (
          <button key={k} className={`pick small ${cls} ${f.style === k ? 'on' : ''}`} onClick={() => set('style')(k)}>
            <span className="pick-ico"><I size={22} stroke={1.8} /></span>
            <span className="pick-title">{t}</span>
            <span className="pick-text">{d}</span>
          </button>
        ))}
      </div>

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

      <Card title="Модель видео" sub="Можно менять для каждого ролика">
        <div className="models">
          {meta && Object.entries(meta.video_models).map(([k, m]) => (
            <button key={k} className={`model ${f.video_model === k ? 'on' : ''}`} onClick={() => set('video_model')(k)}>
              <span className="model-top"><b>{m.label}</b><span className="price">≈ {usd(m.credits * 0.005)} / сцена</span></span>
              <span className="hint">{m.note}</span>
            </button>
          ))}
        </div>
        {!speechOk && <div className="warn-box">Kling не делает точную речь — для диалогов лучше Veo</div>}
      </Card>

      <Card title="Как делать">
        <Toggle value={f.review_script} onChange={set('review_script')} label="Показать сценарий перед генерацией" hint="Поправишь реплики до трат на картинки и видео" />
        <Toggle value={f.review_frames} onChange={set('review_frames')} label="Проверить кадры перед оживлением" hint="Оживление — самая дорогая часть. Плохой кадр можно переделать за копейки" />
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
          <input className="input" placeholder="Тема (необязательно): кошки, офис, Древний Рим…" value={topic} onChange={(e) => setTopic(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && loadIdeas()} />
          <Btn kind="primary" icon={IconSparkles} onClick={loadIdeas}>{ideas ? 'Ещё' : 'Придумать'}</Btn>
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
