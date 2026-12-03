import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { IconCalendarEvent, IconTrash, IconSend, IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconMovie, IconClock, IconCheck, IconAlertTriangle } from '@tabler/icons-react'
import { del, get, post, put } from '../api.js'
import { Btn, Empty, Toggle, fmtDate, fmtTime, fromLocalInput, toLocalInput, usePoll, useToast } from '../ui.jsx'

const PI = { telegram: IconBrandTelegram, youtube: IconBrandYoutube, instagram: IconBrandInstagram, tiktok: IconBrandTiktok }

export default function Calendar() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [edit, setEdit] = useState({})
  usePoll(async () => setData(await get('/schedule')), 15000, [])
  const reload = async () => setData(await get('/schedule'))

  const now = Date.now() / 1000
  const items = data?.items || []
  const upcoming = items.filter((i) => i.status === 'planned' || i.status === 'working')
  const past = items.filter((i) => i.status === 'done' || i.status === 'failed').reverse().slice(0, 15)
  const groups = {}
  upcoming.forEach((i) => { const k = fmtDate(i.at); (groups[k] = groups[k] || []).push(i) })

  const Row = ({ i }) => (
    <div className={`cal-item ${i.status}`}>
      <Link to={`/p/${i.project_id}`} className="cal-cover">{i.cover ? <img src={i.cover} alt="" /> : <IconMovie size={20} />}</Link>
      <div className="cal-body">
        <div className="cal-top">
          <span className="cal-time"><IconClock size={14} />{fmtTime(i.at)}</span>
          <span className="cal-plats">{(i.platforms ? i.platforms.split(',') : Object.keys(PI)).map((k) => { const I = PI[k]; return I ? <I key={k} size={15} /> : null })}
            {i.status === 'planned' && <button className="icon-btn sm danger" onClick={async () => { await del(`/schedule/${i.id}`); toast('Снято'); reload() }} aria-label="Снять"><IconTrash size={16} /></button>}
          </span>
        </div>
        <Link to={`/p/${i.project_id}`} className="cal-title">{i.title || 'Ролик'}</Link>
        {i.pstatus !== 'done' && i.status === 'planned' && <span className="hint">Ролик ещё делается — выйдет, когда будет готов</span>}
        {i.status === 'failed' && <span className="astate red"><IconAlertTriangle size={13} />{i.error || 'ошибка'}</span>}
        {i.status === 'done' && <span className="astate green"><IconCheck size={13} />опубликовано {fmtDate(i.at)}</span>}
        {i.status === 'planned' && (
          <div className="cal-actions">
            {edit[i.id] !== undefined ? (
              <>
                <input className="input small" type="datetime-local" value={edit[i.id]} onChange={(e) => setEdit({ ...edit, [i.id]: e.target.value })} />
                <Btn small kind="primary" onClick={async () => { await put(`/schedule/${i.id}`, { at: fromLocalInput(edit[i.id]) }); setEdit({ ...edit, [i.id]: undefined }); toast('Перенесено'); reload() }}>Сохранить</Btn>
              </>
            ) : (
              <>
                <Btn small icon={IconCalendarEvent} onClick={() => setEdit({ ...edit, [i.id]: toLocalInput(i.at) })}>Перенести</Btn>
                <Btn small icon={IconSend} onClick={async () => { await post(`/schedule/${i.id}/now`); toast('Публикую сейчас'); setTimeout(reload, 3000) }}>Сейчас</Btn>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Календарь</h1><div className="hint">Что и когда выйдет в соцсетях</div></div></div>
      {data && (
        <div className="card">
          <Toggle value={!data.paused} onChange={async (v) => { await put('/settings', { queue_paused: v ? '0' : '1' }); toast(v ? 'Очередь идёт' : 'Очередь на паузе'); reload() }}
            label={data.paused ? 'Очередь на паузе' : 'Очередь идёт'} hint={data.paused ? 'Ничего не публикуется, пока не включишь' : 'Ролики выходят в назначенное время'} />
        </div>
      )}
      {data === null ? <div className="skel" style={{ height: 200 }} /> : upcoming.length === 0 ? (
        <Empty icon={IconCalendarEvent} title="Ничего не запланировано" text="Открой готовый ролик → «Запланировать»" />
      ) : Object.entries(groups).map(([day, list]) => (
        <section key={day} className="cal-day">
          <div className="section-label">{day}{list[0].at - now < 86400 && list[0].at > now && <span className="sl-hint">через {Math.max(1, Math.round((list[0].at - now) / 3600))} ч</span>}</div>
          {list.map((i) => <Row key={i.id} i={i} />)}
        </section>
      ))}
      {past.length > 0 && (
        <section className="cal-day">
          <div className="section-label">Недавно</div>
          {past.map((i) => <Row key={i.id} i={i} />)}
        </section>
      )}
    </div>
  )
}
