import React, { useEffect, useRef, useState } from 'react'
import { IconUpload, IconSparkles, IconEye, IconDeviceFloppy, IconPhoto, IconCheck, IconX, IconMusic, IconTrash } from '@tabler/icons-react'
import { api, del, get, post, put } from '../api.js'
import { Btn, Card, Field, Seg, useToast } from '../ui.jsx'

export default function Brand() {
  const toast = useToast()
  const [s, setS] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [cands, setCands] = useState(null)
  const [hint, setHint] = useState('')
  const [preview, setPreview] = useState('')
  const fileRef = useRef()
  const musicRef = useRef()
  const [tracks, setTracks] = useState([])
  const [upl, setUpl] = useState(false)
  const loadTracks = () => get('/music').then(setTracks).catch(() => {})
  useEffect(() => { get('/settings').then(setS); loadTracks() }, [])
  const uploadTrack = async (e) => {
    const files = [...(e.target.files || [])]
    if (!files.length) return
    setUpl(true)
    for (const f of files) {
      const fd = new FormData()
      fd.append('file', f)
      try { await api('/music', { method: 'POST', body: fd }) } catch (x) { toast(x.message, 'err') }
    }
    setUpl(false)
    e.target.value = ''
    toast('Музыка загружена')
    loadTracks()
  }
  if (!s) return <div className="page narrow"><div className="skel" style={{ height: 300 }} /></div>
  const set = (k) => (v) => { setS((x) => ({ ...x, [k]: v })); setDirty(true) }

  const save = async () => {
    await put('/settings', { brand_name: s.brand_name, brand_handle: s.brand_handle, watermark_pos: s.watermark_pos, watermark_opacity: s.watermark_opacity, sub_mode: s.sub_mode })
    setDirty(false)
    toast('Сохранено')
  }
  const upload = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    try { const r = await api('/brand/logo', { method: 'POST', body: fd }); setS((x) => ({ ...x, brand_logo: r.url })); toast('Логотип загружен') } catch (x) { toast(x.message, 'err') }
    e.target.value = ''
  }
  const generate = async () => {
    setCands([])
    try { setCands(await post('/brand/logo/generate', { name: s.brand_name, hint })) } catch (e) { setCands(null); toast(e.message, 'err') }
  }
  const use = async (url) => { await post('/brand/use', { url }); setS((x) => ({ ...x, brand_logo: url })); toast('Логотип выбран') }
  const doPreview = async () => {
    if (dirty) await save()
    const r = await post('/brand/preview')
    setPreview(r.url + '?t=' + Date.now())
  }

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Бренд и музыка</h1><div className="hint">Логотип, водяной знак и вид субтитров на всех роликах</div></div></div>

      <Card title="Канал">
        <Field label="Название" hint="Используется при генерации логотипа">
          <input className="input" value={s.brand_name} onChange={(e) => set('brand_name')(e.target.value)} placeholder="Например: Кадр за кадром" />
        </Field>
        <Field label="Подпись-водяной знак" hint="Ник или ссылка, которая стоит внизу ролика. Пусто — без подписи">
          <input className="input" value={s.brand_handle} onChange={(e) => set('brand_handle')(e.target.value)} placeholder="@my_channel" />
        </Field>
      </Card>

      <Card title="Логотип" sub="Ставится полупрозрачным значком на каждый ролик">
        <div className="logo-row">
          <div className="logo-box">{s.brand_logo ? <img src={s.brand_logo} alt="" /> : <IconPhoto size={28} stroke={1.4} />}</div>
          <div className="col-gap">
            <Btn icon={IconUpload} onClick={() => fileRef.current.click()}>Загрузить свой</Btn>
            {s.brand_logo && <Btn kind="ghost danger" icon={IconX} onClick={() => use('')}>Убрать</Btn>}
            <input ref={fileRef} type="file" accept="image/*" hidden onChange={upload} />
          </div>
        </div>
        <Field label="Или сгенерировать" hint="3 варианта значка, ≈ $0.27">
          <div className="row-gap">
            <input className="input" value={hint} onChange={(e) => setHint(e.target.value)} placeholder="Кот в очках, хлопушка…" />
            <Btn kind="primary" icon={IconSparkles} onClick={generate} busy={cands && cands.length === 0}>Создать</Btn>
          </div>
        </Field>
        {cands && cands.length > 0 && (
          <div className="cands">
            {cands.map((u) => (
              <button key={u} className={`cand ${s.brand_logo === u ? 'on' : ''}`} onClick={() => use(u)}>
                <img src={u} alt="" />{s.brand_logo === u && <span className="cand-ok"><IconCheck size={14} /></span>}
              </button>
            ))}
          </div>
        )}
      </Card>

      <Card title="Как выглядит на ролике">
        <Field label="Положение знака"><Seg value={s.watermark_pos} onChange={set('watermark_pos')} options={[['bottom', 'Внизу'], ['top', 'Под подписью сверху']]} /></Field>
        <Field label={`Прозрачность знака · ${Math.round((1 - Number(s.watermark_opacity)) * 100)}%`}>
          <input type="range" className="range" min="0.2" max="1" step="0.05" value={s.watermark_opacity} onChange={(e) => set('watermark_opacity')(e.target.value)} />
        </Field>
        <Field label="Субтитры по умолчанию" hint="Авто: 3D-мультики — по одному слову, остальное — фразами">
          <Seg value={s.sub_mode} onChange={set('sub_mode')} options={[['auto', 'Авто'], ['word', 'По слову'], ['phrase', 'Фразами'], ['none', 'Без']]} />
        </Field>
        <div className="row-gap">
          {dirty && <Btn kind="primary" icon={IconDeviceFloppy} onClick={save}>Сохранить</Btn>}
          <Btn icon={IconEye} onClick={doPreview}>Показать пример</Btn>
        </div>
        {preview && <div className="preview"><img src={preview} alt="" /></div>}
      </Card>

      <Card title="Музыкальная библиотека" sub="Свои треки для роликов: выбираешь при создании или в готовом ролике"
        right={<Btn small icon={IconUpload} busy={upl} onClick={() => musicRef.current.click()}>Загрузить</Btn>}>
        <input ref={musicRef} type="file" accept="audio/*" multiple hidden onChange={uploadTrack} />
        {tracks.length === 0 ? <div className="hint">Пока пусто. Без своих треков ИИ сам подбирает музыку под ролик</div> : (
          <div className="tracks">
            {tracks.map((t) => (
              <div key={t.id} className="track">
                <span className="track-ico"><IconMusic size={18} /></span>
                <div className="track-body">
                  <b>{t.name}</b>
                  <audio src={t.url} controls preload="none" />
                </div>
                <button className="icon-btn sm danger" onClick={async () => { await del(`/music/${t.id}`); loadTracks() }} aria-label="Удалить трек"><IconTrash size={16} /></button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
