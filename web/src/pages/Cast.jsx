import React, { useEffect, useState } from 'react'
import { IconUserPlus, IconTrash, IconUsers, IconDeviceFloppy } from '@tabler/icons-react'
import { del, get, post, put } from '../api.js'
import { Btn, Card, Chips, Empty, Field, Modal, VoicePick, useToast } from '../ui.jsx'

const STYLE_L = { photo: 'Фотореализм', pixar: '3D-мульт', cartoon2d: '2D-мульт' }

function Member({ c, meta, onChanged }) {
  const toast = useToast()
  const [v, setV] = useState(c)
  const [dirty, setDirty] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const set = (k) => (x) => { setV((o) => ({ ...o, [k]: x })); setDirty(true) }
  const save = async () => { await put(`/cast/${c.id}`, { name: v.name, look: v.look, voice_id: v.voice_id }); setDirty(false); toast('Сохранено'); onChanged() }
  return (
    <div className="member">
      <div className="member-img">{c.image && <img src={c.image} alt="" />}<span className="member-style">{STYLE_L[c.style]}</span></div>
      <div className="member-body">
        <input className="input bare strong" value={v.name} onChange={(e) => set('name')(e.target.value)} />
        <textarea className="input bare small" rows={3} value={v.look} onChange={(e) => set('look')(e.target.value)} />
        {meta && <VoicePick meta={meta} value={v.voice_id} onChange={set('voice_id')} />}
        <div className="row-between">
          <span className="hint">{c.uses ? `в роликах: ${c.uses}` : 'ещё не снимался'}</span>
          <span className="row-gap tight">
            {dirty && <Btn small kind="primary" icon={IconDeviceFloppy} onClick={save}>Сохранить</Btn>}
            <button className="icon-btn sm danger" onClick={() => setConfirm(true)} aria-label="Убрать из труппы"><IconTrash size={16} /></button>
          </span>
        </div>
      </div>
      <Modal open={confirm} onClose={() => setConfirm(false)} title={`Убрать «${c.name}» из труппы?`}>
        <p className="hint">Готовые ролики с ним не изменятся.</p>
        <div className="row-gap end"><Btn onClick={() => setConfirm(false)}>Отмена</Btn><Btn kind="danger-solid" icon={IconTrash} onClick={async () => { await del(`/cast/${c.id}`); setConfirm(false); onChanged() }}>Убрать</Btn></div>
      </Modal>
    </div>
  )
}

export default function Cast() {
  const toast = useToast()
  const [list, setList] = useState(null)
  const [meta, setMeta] = useState(null)
  const [style, setStyle] = useState('all')
  const [create, setCreate] = useState(null)
  const load = () => get('/cast').then(setList)
  useEffect(() => { load(); get('/meta').then(setMeta) }, [])

  const shown = (list || []).filter((c) => style === 'all' || c.style === style)
  const make = async () => {
    try {
      await post('/cast', create)
      toast('Герой готов')
      setCreate(null)
      load()
    } catch (e) { toast(e.message, 'err') }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div><h1>Труппа</h1><div className="hint">Постоянные герои канала: одно лицо и один голос во всех роликах</div></div>
        <Btn kind="primary" icon={IconUserPlus} onClick={() => setCreate({ name: '', look: '', style: 'pixar', voice_id: '' })}>Новый</Btn>
      </div>
      <div className="filters">
        <Chips value={style} onChange={setStyle} options={[['all', 'Все'], ['pixar', '3D-мульт'], ['cartoon2d', '2D-мульт'], ['photo', 'Фотореализм']]} />
      </div>
      {list === null ? <div className="cast-grid">{[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 180 }} />)}</div>
        : shown.length === 0 ? (
          <Empty icon={IconUsers} title="Труппа пуста" text="Открой удачный ролик и нажми «В труппу» у героя — или создай героя здесь"
            action={<Btn kind="primary" icon={IconUserPlus} onClick={() => setCreate({ name: '', look: '', style: 'pixar', voice_id: '' })}>Новый герой</Btn>} />
        ) : (
          <div className="cast-grid">{shown.map((c) => <Member key={c.id} c={c} meta={meta} onChanged={load} />)}</div>
        )}

      <Modal open={!!create} onClose={() => setCreate(null)} title="Новый герой">
        {create && (
          <>
            <Field label="Имя"><input className="input" value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })} placeholder="Например: Ворчливый Мозг" /></Field>
            <Field label="Внешность" hint="Можно по-русски: вид, возраст, одежда, цвета, детали">
              <textarea className="input" rows={3} value={create.look} onChange={(e) => setCreate({ ...create, look: e.target.value })} placeholder="Розовый мозг в очках и вязаной шапке, уставший, с кружкой кофе" />
            </Field>
            <Field label="Стиль"><Chips value={create.style} onChange={(v) => setCreate({ ...create, style: v })} options={[['pixar', '3D-мульт'], ['cartoon2d', '2D-мульт'], ['photo', 'Фотореализм']]} /></Field>
            {meta && <Field label="Голос"><VoicePick meta={meta} value={create.voice_id || Object.keys(meta.voice_info)[0]} onChange={(v) => setCreate({ ...create, voice_id: v })} /></Field>}
            <div className="row-gap end">
              <Btn onClick={() => setCreate(null)}>Отмена</Btn>
              <Btn kind="primary" icon={IconUserPlus} onClick={make}>Создать · ≈ $0.09</Btn>
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}
