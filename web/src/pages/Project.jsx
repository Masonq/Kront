import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  IconArrowLeft, IconRefresh, IconPlayerStop, IconTrash, IconCheck, IconPencil, IconDownload, IconSend,
  IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconPhoto, IconMovie, IconUser,
  IconLoader2, IconAlertTriangle, IconChevronDown, IconExternalLink, IconWand, IconDeviceFloppy, IconPlayerPlay,
} from '@tabler/icons-react'
import { get, post, put, del, usd, STAGES, FORMAT_LABEL, STYLE_LABEL } from '../api.js'
import { AutoText, Badge, Bar, Btn, Card, Field, Modal, Seg, Toggle, usePoll, useToast } from '../ui.jsx'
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

export default function Project() {
  const { id } = useParams()
  const nav = useNavigate()
  const toast = useToast()
  const [p, setP] = useState(null)
  const [draft, setDraft] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [channels, setChannels] = useState(null)
  const [logOpen, setLogOpen] = useState(false)
  const [viewer, setViewer] = useState(null)
  const [confirmDel, setConfirmDel] = useState(false)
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
  useEffect(() => { get('/channels').then(setChannels).catch(() => {}) }, [])

  if (!p || !draft) return <div className="page"><div className="skel" style={{ height: 60 }} /><div className="skel" style={{ height: 420, marginTop: 16 }} /></div>

  const am = assetMap(p)
  const busy = ['running', 'queued'].includes(p.status) || p.running
  const editable = !busy
  const sc = draft
  const chars = sc.characters || []
  const scenes = sc.scenes || []
  const charName = (cid) => (cid === 'narrator' ? 'Рассказчик' : chars.find((c) => c.id === cid)?.name || '—')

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
  const approveScript = async () => {
    if (dirty) await saveScript()
    await act('approve', { what: 'script' }, 'Поехали — генерирую')()
  }
  const remove = async () => { await del(`/projects/${id}`); toast('Ролик удалён'); nav('/') }

  const stageIdx = Math.max(0, STAGES.findIndex(([k]) => k === (p.status === 'done' ? 'done' : p.stage)))
  const stages = STAGES.filter(([k]) => k !== 'voice' || p.format === 'fact')
  const cost = p.credits * 0.005 + p.usd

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
          <span>Потрачено {usd(cost)}</span>{p.duration > 0 && <span>{Math.round(p.duration)} с</span>}
        </div>
        {p.status !== 'done' && (
          <div className="stepper-cap"><span>{stageLabel(p) || 'В очереди'}</span><span>{Math.round(p.progress)}%</span></div>
        )}
        {p.status !== 'done' && (
          <div className="stepper">
            {stages.map(([k, l]) => {
              const i = STAGES.findIndex(([x]) => x === k)
              const st = i < stageIdx ? 'done' : i === stageIdx ? (p.status === 'failed' ? 'fail' : 'cur') : ''
              return <div key={k} className={`step ${st}`}><i />{l}</div>
            })}
          </div>
        )}
        {p.status !== 'done' && <Bar value={p.progress} tone={p.status === 'failed' ? 'red' : p.status === 'review' ? 'amber' : ''} />}
        <div className="proj-actions">
          {busy && <Btn small icon={IconPlayerStop} onClick={act('stop', {}, 'Остановлено')}>Стоп</Btn>}
          {['failed', 'stopped'].includes(p.status) && <Btn small kind="primary" icon={IconRefresh} onClick={act('retry', {}, 'Продолжаю с места остановки')}>Продолжить</Btn>}
          {p.final && <a className="btn ghost sm" href={p.final} download={`kadro_${p.id}.mp4`}><IconDownload size={16} /><span>Скачать</span></a>}
          <Btn small kind="ghost danger" icon={IconTrash} onClick={() => setConfirmDel(true)}>Удалить</Btn>
        </div>
        {p.status === 'failed' && p.error && <div className="err-box big"><IconAlertTriangle size={18} /><span>{p.error}</span></div>}
      </div>

      {p.status === 'review' && p.review === 'script' && (
        <div className="review">
          <div><b>Проверь сценарий</b><div className="hint">Поправь реплики и сцены ниже. Картинки и видео ещё не заказаны — денег не потрачено.</div></div>
          <div className="review-actions">
            <Btn icon={IconWand} onClick={act('rescript', {}, 'Пишу новый сценарий')}>Переписать</Btn>
            <Btn kind="primary" icon={IconCheck} onClick={approveScript}>Генерировать</Btn>
          </div>
        </div>
      )}
      {p.status === 'review' && p.review === 'frames' && (
        <div className="review">
          <div><b>Проверь кадры</b><div className="hint">Не нравится кадр — нажми «Кадр» у сцены. Оживление дороже, поэтому проверяем до него.</div></div>
          <div className="review-actions"><Btn kind="primary" icon={IconPlayerPlay} onClick={act('approve', { what: 'frames' }, 'Оживляю сцены')}>Оживить</Btn></div>
        </div>
      )}

      <div className={`proj-grid ${p.final ? '' : 'nofinal'}`}>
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
            <div className="subs-bar">
              <div className="subs-head"><span>Субтитры</span><span className="hint">{busy ? 'Пересобираю…' : 'бесплатно, без генерации'}</span></div>
              <Seg value={p.opts?.sub_mode || 'auto'} onChange={(v) => post(`/projects/${id}/options`, { sub_mode: v }).then(() => { toast(v === 'none' ? 'Убираю субтитры' : 'Меняю субтитры'); load() })}
                options={[['auto', 'Авто'], ['word', 'По слову'], ['phrase', 'Фразами'], ['none', 'Выкл']]} />
            </div>
          )}

          <Card title="Публикация" sub={p.final ? 'Подпись и теги ниже' : 'Станет доступна, когда ролик будет готов'}>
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
            {p.final && channels && PLAT.some(([k]) => channels[k]?.ok) && (
              <Btn kind="primary" wide icon={IconSend} onClick={() => post(`/projects/${id}/publish`, {}).then(() => { toast('Публикую во все каналы'); load() })}>Опубликовать везде</Btn>
            )}
            <Toggle value={p.publish_auto} onChange={(v) => post(`/projects/${id}/options`, { publish_auto: v }).then(load)} label="Опубликовать автоматически, когда будет готов" />
          </Card>

          <PostCard p={p} reload={load} />
        </div>

        <div className="proj-right">
          {chars.length > 0 && (
            <Card title="Герои" sub="Один вид во всех сценах">
              <div className="chars">
                {chars.map((c, i) => {
                  const a = am[`char:${c.id}`]
                  return (
                    <div key={c.id} className="char">
                      <div className="char-img" onClick={() => a?.url && setViewer({ type: 'img', url: a.url })}>
                        {a?.url ? <img src={a.url} alt="" /> : <IconUser size={26} stroke={1.4} />}
                      </div>
                      <div className="char-body">
                        <input className="input bare strong" value={c.name} disabled={!editable} onChange={(e) => upd((d) => { d.characters[i].name = e.target.value })} />
                        <AutoText className="bare small" value={c.look} disabled={!editable} onChange={(e) => upd((d) => { d.characters[i].look = e.target.value })} placeholder="Внешность (англ.)" />
                        {p.format === 'dialog' && <input className="input bare small" value={c.voice} disabled={!editable} onChange={(e) => upd((d) => { d.characters[i].voice = e.target.value })} placeholder="Голос (англ.)" />}
                        <div className="row-between">
                          <AssetState a={a} />
                          {a && editable && <Btn small icon={IconRefresh} title="Переделает и кадры с этим героем" onClick={act('regen', { kind: 'char', key: c.id }, 'Переделываю героя')}>Заново</Btn>}
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>
          )}

          <Card title="Сцены" sub={p.format === 'fact' ? 'Текст рассказчика и картинка' : 'Реплики и что в кадре'}
            right={dirty && <Btn small kind="primary" icon={IconDeviceFloppy} onClick={saveScript}>Сохранить</Btn>}>
            <Field label="Подпись сверху" hint="Висит весь ролик, как «Тот самый глава семьи». Пусто — без подписи">
              <input className="input" value={sc.top_text || ''} disabled={!editable} onChange={(e) => upd((d) => { d.top_text = e.target.value })} />
            </Field>
            <div className="scenes">
              {scenes.map((s, i) => {
                const fr = am[`frame:${s.id}`]
                const cl = am[`clip:${s.id}`]
                return (
                  <div key={s.id} className="scene">
                    <div className="scene-media">
                      <div className="scene-n">{i + 1}</div>
                      {cl?.url ? (
                        <button className="scene-thumb" onClick={() => setViewer({ type: 'video', url: cl.url })}>
                          {fr?.url && <img src={fr.url} alt="" />}<span className="scene-play"><IconPlayerPlay size={18} /></span>
                        </button>
                      ) : fr?.url ? (
                        <button className="scene-thumb" onClick={() => setViewer({ type: 'img', url: fr.url })}><img src={fr.url} alt="" /></button>
                      ) : (
                        <div className="scene-thumb empty">{fr?.status === 'working' ? <IconLoader2 size={20} className="spin" /> : <IconPhoto size={22} stroke={1.4} />}</div>
                      )}
                    </div>
                    <div className="scene-body">
                      <div className="scene-top">
                        {p.format === 'dialog' || (p.format === 'meme' && chars.length) ? (
                          <select className="input bare sel" value={s.speaker} disabled={!editable} onChange={(e) => upd((d) => { d.scenes[i].speaker = e.target.value })}>
                            <option value="">Без реплики</option>
                            {chars.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                          </select>
                        ) : <span className="scene-who">{charName(s.speaker) || '—'}</span>}
                        {(fr || cl) && !(fr?.status === 'done' && cl?.status === 'done') && (
                          <span className="scene-states"><span className="mini">Кадр <AssetState a={fr} /></span><span className="mini">Видео <AssetState a={cl} /></span></span>
                        )}
                      </div>
                      {(s.speaker || p.format !== 'meme') && (
                        <AutoText className="line" minRows={2} value={s.line} disabled={!editable} placeholder={p.format === 'fact' ? 'Текст рассказчика' : 'Реплика'}
                          onChange={(e) => upd((d) => { d.scenes[i].line = e.target.value })} />
                      )}
                      <details className="scene-more">
                        <summary>Что в кадре <IconChevronDown size={14} /></summary>
                        <textarea className="input small" rows={4} value={s.shot} disabled={!editable} onChange={(e) => upd((d) => { d.scenes[i].shot = e.target.value })} />
                        <input className="input small" value={s.action} disabled={!editable} placeholder="Движение" onChange={(e) => upd((d) => { d.scenes[i].action = e.target.value })} />
                        <input className="input small" value={s.camera} disabled={!editable} placeholder="Камера" onChange={(e) => upd((d) => { d.scenes[i].camera = e.target.value })} />
                      </details>
                      {(fr || cl) && editable && (
                        <div className="scene-actions">
                          {fr && <Btn small icon={IconPhoto} onClick={act('regen', { kind: 'frame', key: s.id }, `Переделываю кадр ${i + 1}`)}>Кадр</Btn>}
                          {cl && <Btn small icon={IconMovie} onClick={act('regen', { kind: 'clip', key: s.id }, `Переоживляю сцену ${i + 1}`)}>Видео</Btn>}
                          {(fr?.error || cl?.error) && <span className="hint err-text">{(cl?.error || fr?.error).slice(0, 90)}</span>}
                        </div>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
            {dirty && (
              <div className="save-bar">
                <span className="hint">{p.status === 'done' ? 'Переделаются только изменённые сцены' : 'Есть несохранённые правки'}</span>
                <div className="row-gap">
                  <Btn small onClick={() => { setDraft(JSON.parse(JSON.stringify(p.script))); setDirty(false) }}>Отмена</Btn>
                  <Btn small kind="primary" icon={IconDeviceFloppy} onClick={saveScript}>Сохранить</Btn>
                </div>
              </div>
            )}
          </Card>

          <Card title="Журнал" right={<button className="link-btn" onClick={() => setLogOpen(!logOpen)}>{logOpen ? 'Свернуть' : 'Показать'}<IconChevronDown size={15} style={{ transform: logOpen ? 'rotate(180deg)' : '' }} /></button>}>
            {(logOpen ? p.events : p.events.slice(0, 3)).map((e, i) => (
              <div key={i} className={`log ${e.level}`}><span>{new Date(e.ts * 1000).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })}</span>{e.text}</div>
            ))}
            {p.idea && <div className="hint" style={{ marginTop: 10 }}>Идея: {p.idea}</div>}
          </Card>
        </div>
      </div>

      <Modal open={!!viewer} onClose={() => setViewer(null)} title={viewer?.type === 'video' ? 'Сцена' : 'Кадр'}>
        {viewer?.type === 'video' ? <video className="viewer" src={viewer.url} controls autoPlay playsInline /> : viewer && <img className="viewer" src={viewer.url} alt="" />}
      </Modal>
      <Modal open={confirmDel} onClose={() => setConfirmDel(false)} title="Удалить ролик?">
        <p className="hint">Файлы ролика удалятся с сервера. Уже опубликованное в соцсетях останется.</p>
        <div className="row-gap end"><Btn onClick={() => setConfirmDel(false)}>Отмена</Btn><Btn kind="danger-solid" icon={IconTrash} onClick={remove}>Удалить</Btn></div>
      </Modal>
    </div>
  )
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
