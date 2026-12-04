import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconLink, IconDownload, IconUpload, IconSparkles, IconX, IconCheck, IconRefresh, IconMovie } from '@tabler/icons-react'
import { api, get, post, usd, waitJob } from '../api.js'
import { Btn, Card, Field, Seg, useToast } from '../ui.jsx'

const STYLES = [['photo', 'Как в жизни'], ['pixar', '3D-мульт'], ['cartoon2d', '2D-мульт']]
const WHO = ['Капибары в ушанках', 'Коты в домашней одежде', 'Бабушки на кухне', 'Медведи в пиджаках', 'Пингвины в офисе', 'Гуси в спортивках']
const WHERE = ['Деревенская изба', 'Офис открытого типа', 'Космический корабль', 'Гараж', 'Пляж', 'Сельский магазин']

export default function Remake() {
  const toast = useToast()
  const nav = useNavigate()
  const fileRef = useRef()
  const [refs, setRefs] = useState([])
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [ref, setRef] = useState(null)
  const [f, setF] = useState({ who: '', where: '', style: 'photo', top_text: '', quality: 'final' })
  const [price, setPrice] = useState(null)
  const [creating, setCreating] = useState(false)
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v }))

  useEffect(() => { get('/refs').then(setRefs).catch(() => {}) }, [])
  useEffect(() => {
    if (!ref) { setPrice(null); return }
    get(`/refs/${ref.id}/remix_price?quality=${f.quality}`).then(setPrice).catch(() => setPrice(null))
  }, [ref, f.quality])

  const pick = (r) => { setRef(r); setF((x) => ({ ...x, top_text: r.caption_text || '' })) }
  const fetchUrl = async (u) => {
    const link = (u ?? url).trim()
    if (!link || busy) return
    setBusy(true)
    try {
      const r = await waitJob(post('/refs/url', { url: link }))
      setRefs((x) => [r, ...x.filter((i) => i.id !== r.id)]); pick(r); setUrl('')
    } catch (e) { toast(e.message, 'err') }
    setBusy(false)
  }
  const upload = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await waitJob(api('/refs', { method: 'POST', body: fd }))
      setRefs((x) => [r, ...x]); pick(r)
    } catch (x) { toast(x.message, 'err') }
    setBusy(false)
  }
  const create = async () => {
    if (!ref) return toast('Сначала добавь ролик', 'err')
    if (!f.who.trim()) return toast('Напиши, кто будет вместо героев', 'err')
    setCreating(true)
    try {
      const r = await post('/projects', {
        format: 'remix', style: f.style, lang: 'ru', ref_id: ref.id, idea: f.who.trim(), place: f.where.trim(),
        top_text: f.top_text, quality: f.quality,
      })
      nav(`/p/${r.id}`)
    } catch (e) { toast(e.message, 'err') }
    setCreating(false)
  }

  return (
    <div className="page narrow">
      <div className="page-head">
        <div><h1>Новый ролик</h1><div className="hint">Озвучка остаётся как в оригинале, а герои и место — новые</div></div>
      </div>

      <Card title="1. Ролик-оригинал" sub="Ссылка на Reels, TikTok, Shorts или файл с телефона">
        <div className="url-row">
          <span className="url-ico"><IconLink size={18} /></span>
          <input className="input" inputMode="url" value={url} disabled={busy} placeholder="Вставь ссылку на ролик"
            onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && fetchUrl()}
            onPaste={(e) => { const t = (e.clipboardData.getData('text') || '').trim(); if (/^https?:\/\//.test(t) && !url.trim()) { e.preventDefault(); setUrl(t); fetchUrl(t) } }} />
          <Btn small kind="primary" icon={IconDownload} busy={busy} disabled={!url.trim()} onClick={() => fetchUrl()}>Взять</Btn>
        </div>
        <input ref={fileRef} type="file" accept="video/*" hidden onChange={upload} />
        <Btn small icon={IconUpload} disabled={busy} onClick={() => fileRef.current.click()}>Загрузить файл</Btn>
        {busy && <div className="hint busy-hint" style={{ marginTop: 10 }}>Скачиваю и смотрю ролик — обычно до минуты</div>}
        {refs.length > 0 && (
          <div className="ref-list" style={{ marginTop: 14 }}>
            {refs.slice(0, 10).map((r) => (
              <div key={r.id} className="ref-item">
                <button className={`ref-chip ${ref?.id === r.id ? 'on' : ''}`} onClick={() => pick(r)}>
                  {r.sheet ? <img src={r.sheet} alt="" /> : <span className="ref-ph"><IconMovie size={22} /></span>}
                  <span>{r.caption_text || (r.failed ? `Ролик · ${Math.round(r.duration || 0)} с` : r.summary) || 'Ролик'}</span>
                </button>
                {ref?.id === r.id && <span className="ref-ok"><IconCheck size={13} stroke={3} /></span>}
                <button className="ref-del" onClick={async () => { await api(`/refs/${r.id}`, { method: 'DELETE' }); setRefs((x) => x.filter((i) => i.id !== r.id)); if (ref?.id === r.id) setRef(null) }} aria-label="Удалить"><IconX size={15} stroke={2.4} /></button>
              </div>
            ))}
          </div>
        )}
      </Card>

      {ref && (
        <>
          <Card title="2. Кто и где" sub="Позы, жесты, ракурс и монтаж останутся как в оригинале">
            <Field label="Кто вместо героев">
              <input className="input" value={f.who} onChange={(e) => set('who')(e.target.value)} placeholder="Например: капибара в ушанке и капибара-жена в свитере" />
            </Field>
            <div className="chips-row">{WHO.map((w) => <button key={w} className={`chip-mini ${f.who === w ? 'on' : ''}`} onClick={() => set('who')(w)}>{w}</button>)}</div>
            <Field label="Где происходит" hint="Пусто — останется место из оригинала">
              <input className="input" value={f.where} onChange={(e) => set('where')(e.target.value)} placeholder="Например: деревенская изба" />
            </Field>
            <div className="chips-row">{WHERE.map((w) => <button key={w} className={`chip-mini ${f.where === w ? 'on' : ''}`} onClick={() => set('where')(f.where === w ? '' : w)}>{w}</button>)}</div>
            <Field label="Как выглядит"><Seg value={f.style} onChange={set('style')} options={STYLES} /></Field>
          </Card>

          <Card title="3. Подпись и качество">
            <Field label="Подпись сверху" hint="Взял из оригинала — можно поменять или стереть">
              <input className="input" value={f.top_text} onChange={(e) => set('top_text')(e.target.value)} />
            </Field>
            <Field label="Качество" hint={f.quality === 'draft' ? 'Примерно в 4 раза дешевле, видео попроще' : 'Хорошее качество для публикации'}>
              <Seg value={f.quality} onChange={set('quality')} options={[['final', 'Хорошее'], ['draft', 'Черновик']]} />
            </Field>
            <p className="hint">Сначала нарисую кадры с новыми героями и покажу тебе. Видео делаю только после твоего «Всё ок».</p>
          </Card>
        </>
      )}

      <div className="create-bar">
        <div>
          <div className="hint">{price ? `${price.seconds} с · планов: ${price.shots}` : 'Примерная цена'}</div>
          <div className="price-big">{price ? `≈ ${usd(price.usd)}` : '—'}</div>
        </div>
        <Btn kind="primary" icon={IconSparkles} busy={creating} disabled={!ref} onClick={create}>Создать ролик</Btn>
      </div>
    </div>
  )
}
