import React, { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { IconUserPlus, IconTrash, IconUsers, IconDeviceFloppy, IconMapPin, IconPlus, IconMovie, IconPlayerTrackNext, IconCheck } from '@tabler/icons-react'
import { del, get, post, put } from '../api.js'
import { Ava, Btn, Card, Chips, Empty, Field, Modal, Seg, Toggle, VoicePick, useToast } from '../ui.jsx'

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
      <div className="member-img">{c.image && <Ava src={c.image} />}<span className="member-style">{STYLE_L[c.style]}</span></div>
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

export default function Studio() {
  const [sp, setSp] = useSearchParams()
  const tab = sp.get('tab') || 'cast'
  const tabs = [['cast', 'Герои'], ['locations', 'Локации'], ['series', 'Сериалы']]
  return (
    <div className="page">
      {tab === 'cast' && <Cast tabs={<Tabs tab={tab} tabs={tabs} setSp={setSp} />} />}
      {tab === 'locations' && <Locations tabs={<Tabs tab={tab} tabs={tabs} setSp={setSp} />} />}
      {tab === 'series' && <Series tabs={<Tabs tab={tab} tabs={tabs} setSp={setSp} />} />}
    </div>
  )
}

function Tabs({ tab, tabs, setSp }) {
  return <div className="tabs">{tabs.map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setSp(k === 'cast' ? {} : { tab: k })}>{l}</button>)}</div>
}

const STYLE_OPTS = [['pixar', '3D-мульт'], ['cartoon2d', '2D-мульт'], ['photo', 'Фотореализм']]

function Cast({ tabs }) {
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
    <>
      <div className="page-head">
        <div><h1>Труппа</h1><div className="hint">Постоянные герои канала: одно лицо и один голос во всех роликах</div></div>
        <Btn kind="primary" icon={IconUserPlus} onClick={() => setCreate({ name: '', look: '', style: 'pixar', voice_id: '' })}>Новый</Btn>
      </div>
      {tabs}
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
            <p className="hint" style={{ marginTop: 10 }}>Рисую героя сразу с 4 сторон — так он одинаковый во всех сценах</p>
          </>
        )}
      </Modal>
    </>
  )
}

function Locations({ tabs }) {
  const toast = useToast()
  const [list, setList] = useState(null)
  const [style, setStyle] = useState('all')
  const [create, setCreate] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const load = () => get('/locations').then(setList)
  useEffect(() => { load() }, [])
  const shown = (list || []).filter((c) => style === 'all' || c.style === style)
  const make = async () => {
    try { await post('/locations', create); toast('Локация готова'); setCreate(null); load() } catch (e) { toast(e.message, 'err') }
  }
  const empty = { name: '', description: '', style: 'pixar' }
  return (
    <>
      <div className="page-head">
        <div><h1>Локации</h1><div className="hint">Постоянные места действия: кухня героев, офис, двор — один фон во всех роликах</div></div>
        <Btn kind="primary" icon={IconPlus} onClick={() => setCreate(empty)}>Новая</Btn>
      </div>
      {tabs}
      <div className="filters">
        <Chips value={style} onChange={setStyle} options={[['all', 'Все'], ...STYLE_OPTS]} />
      </div>
      {list === null ? <div className="loc-grid">{[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 220 }} />)}</div>
        : shown.length === 0 ? (
          <Empty icon={IconMapPin} title="Локаций пока нет" text="Открой удачный ролик и нажми «В локации» — или опиши место здесь"
            action={<Btn kind="primary" icon={IconPlus} onClick={() => setCreate(empty)}>Новая локация</Btn>} />
        ) : (
          <div className="loc-grid">
            {shown.map((l) => (
              <div key={l.id} className="loc-card">
                <img src={l.image} alt="" />
                <div className="loc-body">
                  <b>{l.name}</b>
                  <span className="hint">{l.description}</span>
                  <div className="loc-foot">
                    <span className="hint">{l.uses ? `в роликах: ${l.uses}` : STYLE_L[l.style]}</span>
                    <button className="icon-btn sm danger" onClick={() => setConfirm(l)} aria-label="Удалить"><IconTrash size={16} /></button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      <Modal open={!!create} onClose={() => setCreate(null)} title="Новая локация">
        {create && (
          <>
            <Field label="Название"><input className="input" value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })} placeholder="Например: Кухня бабушки" /></Field>
            <Field label="Как выглядит" hint="Можно по-русски: место, время суток, свет, детали">
              <textarea className="input" rows={3} value={create.description} onChange={(e) => setCreate({ ...create, description: e.target.value })} placeholder="Тесная советская кухня вечером, жёлтая лампа, холодильник с магнитами" />
            </Field>
            <Field label="Стиль"><Chips value={create.style} onChange={(v) => setCreate({ ...create, style: v })} options={STYLE_OPTS} /></Field>
            <div className="row-gap end">
              <Btn onClick={() => setCreate(null)}>Отмена</Btn>
              <Btn kind="primary" icon={IconMapPin} onClick={make}>Создать · ≈ $0.09</Btn>
            </div>
          </>
        )}
      </Modal>
      <Modal open={!!confirm} onClose={() => setConfirm(null)} title={`Удалить «${confirm?.name}»?`}>
        <p className="hint">Готовые ролики не изменятся.</p>
        <div className="row-gap end"><Btn onClick={() => setConfirm(null)}>Отмена</Btn><Btn kind="danger-solid" icon={IconTrash} onClick={async () => { await del(`/locations/${confirm.id}`); setConfirm(null); load() }}>Удалить</Btn></div>
      </Modal>
    </>
  )
}

function Series({ tabs }) {
  const toast = useToast()
  const nav = useNavigate()
  const [list, setList] = useState(null)
  const [cast, setCast] = useState([])
  const [locs, setLocs] = useState([])
  const [create, setCreate] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const load = () => get('/series').then(setList)
  useEffect(() => { load(); get('/cast').then(setCast); get('/locations').then(setLocs) }, [])
  const empty = { name: '', premise: '', style: 'pixar', lang: 'ru', cast: [], location: '' }
  const make = async () => {
    try { await post('/series', create); toast('Сериал создан'); setCreate(null); load() } catch (e) { toast(e.message, 'err') }
  }
  const next = async (s) => {
    try { const r = await post(`/series/${s.id}/next`, {}); toast('Пишу новую серию'); nav(`/p/${r.id}`) } catch (e) { toast(e.message, 'err') }
  }
  const toggleCast = (id) => setCreate((c) => ({ ...c, cast: c.cast.includes(id) ? c.cast.filter((x) => x !== id) : [...c.cast, id].slice(0, 3) }))
  return (
    <>
      <div className="page-head">
        <div><h1>Сериалы</h1><div className="hint">Одни герои, сквозной сюжет. Каждая серия 30–40 секунд с крючком на следующую</div></div>
        <Btn kind="primary" icon={IconPlus} onClick={() => setCreate(empty)}>Новый</Btn>
      </div>
      {tabs}
      {list === null ? <div className="skel" style={{ height: 200 }} />
        : list.length === 0 ? (
          <Empty icon={IconMovie} title="Сериалов пока нет" text="Придумай завязку и выбери героев из труппы — серии будут выходить по порядку, в том числе автопилотом"
            action={<Btn kind="primary" icon={IconPlus} onClick={() => setCreate(empty)}>Новый сериал</Btn>} />
        ) : list.map((s) => (
          <div key={s.id} className="series-card">
            <div className="series-top">
              <div>
                <b>{s.name}</b>
                <span className="hint">{s.premise}</span>
                <span className="series-meta">
                  <span className="chip-mini">{STYLE_L[s.style]}</span>
                  <span className="chip-mini">{s.lang === 'ru' ? 'Русский' : 'English'}</span>
                  <span className="chip-mini">Серий: {s.count}</span>
                  {s.location_id > 0 && <span className="chip-mini"><IconMapPin size={12} />{locs.find((l) => l.id === s.location_id)?.name || 'локация'}</span>}
                </span>
              </div>
              <button className="icon-btn sm danger" onClick={() => setConfirm(s)} aria-label="Удалить"><IconTrash size={16} /></button>
            </div>
            {s.episodes.length > 0 && (
              <div className="eps">
                {s.episodes.map((e, i) => (
                  <Link key={e.id} to={`/p/${e.id}`} className="ep">
                    <span className="ep-img">{e.cover ? <img src={e.cover} alt="" /> : s.count - i}</span>
                    <span className="ep-t">{s.count - i}. {e.title || 'Пишется…'}</span>
                  </Link>
                ))}
              </div>
            )}
            <div className="series-actions">
              <Btn small kind="primary" icon={IconPlayerTrackNext} onClick={() => next(s)}>Серия {s.count + 1}</Btn>
              <Toggle value={!!s.active} onChange={async (v) => { await put(`/series/${s.id}`, { active: v }); load() }} label="Выпускает автопилот" />
            </div>
          </div>
        ))}
      <Modal open={!!create} onClose={() => setCreate(null)} title="Новый сериал">
        {create && (
          <>
            <Field label="Название"><input className="input" value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })} placeholder="Например: Пчеловод и ленивые пчёлы" /></Field>
            <Field label="Завязка" hint="Кто герои, где живут, в чём вечный конфликт">
              <textarea className="input" rows={3} value={create.premise} onChange={(e) => setCreate({ ...create, premise: e.target.value })} placeholder="Уставший пчеловод пытается заставить ленивых пчёл работать, а они каждый раз находят хитрую отмазку" />
            </Field>
            <Field label="Стиль"><Chips value={create.style} onChange={(v) => setCreate({ ...create, style: v, cast: [], location: '' })} options={STYLE_OPTS} /></Field>
            <Field label="Язык"><Seg value={create.lang} onChange={(v) => setCreate({ ...create, lang: v })} options={[['ru', 'Русский'], ['en', 'English']]} /></Field>
            <Field label="Герои из труппы" hint={cast.filter((c) => c.style === create.style).length ? 'До трёх. Без героев ИИ придумает их в первой серии' : 'В этом стиле труппа пуста — герои появятся в первой серии'}>
              <div className="cast-pick">
                {cast.filter((c) => c.style === create.style).map((c) => (
                  <button key={c.id} className={`cast-chip ${create.cast.includes(c.id) ? 'on' : ''}`} onClick={() => toggleCast(c.id)}>
                    <span className="cast-ava">{c.image && <Ava src={c.image} />}{create.cast.includes(c.id) && <span className="cast-ok"><IconCheck size={13} stroke={3} /></span>}</span>
                    <span className="cast-name">{c.name}</span>
                  </button>
                ))}
              </div>
            </Field>
            {locs.filter((l) => l.style === create.style).length > 0 && (
              <Field label="Локация">
                <div className="loc-pick">
                  <button className={`loc-chip none ${!create.location ? 'on' : ''}`} onClick={() => setCreate({ ...create, location: '' })}><span>Разные</span></button>
                  {locs.filter((l) => l.style === create.style).map((l) => (
                    <button key={l.id} className={`loc-chip ${create.location === l.id ? 'on' : ''}`} onClick={() => setCreate({ ...create, location: l.id })}><img src={l.image} alt="" /><span>{l.name}</span></button>
                  ))}
                </div>
              </Field>
            )}
            <div className="row-gap end">
              <Btn onClick={() => setCreate(null)}>Отмена</Btn>
              <Btn kind="primary" icon={IconPlus} onClick={make}>Создать</Btn>
            </div>
          </>
        )}
      </Modal>
      <Modal open={!!confirm} onClose={() => setConfirm(null)} title={`Удалить сериал «${confirm?.name}»?`}>
        <p className="hint">Готовые серии останутся в роликах.</p>
        <div className="row-gap end"><Btn onClick={() => setConfirm(null)}>Отмена</Btn><Btn kind="danger-solid" icon={IconTrash} onClick={async () => { await del(`/series/${confirm.id}`); setConfirm(null); load() }}>Удалить</Btn></div>
      </Modal>
    </>
  )
}
