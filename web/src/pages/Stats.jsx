import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { IconRefresh, IconChartBar, IconEye, IconHeart, IconMessageCircle, IconMovie } from '@tabler/icons-react'
import { get, ago, FORMAT_LABEL, STYLE_LABEL } from '../api.js'
import { Btn, Card, Empty, Seg, fmtNum, useToast } from '../ui.jsx'

const GROUPS = [['rubric', 'Рубрики'], ['format', 'Форматы'], ['style', 'Стили']]

export default function Stats() {
  const toast = useToast()
  const [a, setA] = useState(null)
  const [meta, setMeta] = useState(null)
  const [g, setG] = useState('rubric')
  useEffect(() => { get('/analytics').then(setA); get('/meta').then(setMeta).catch(() => {}) }, [])

  const refresh = async () => {
    try { setA(await get('/analytics?refresh=1')); toast('Статистика обновлена') } catch (e) { toast(e.message, 'err') }
  }
  const label = (grp, k) => {
    if (k === '—') return grp === 'rubric' ? 'Без рубрики' : '—'
    if (grp === 'rubric') return meta?.rubrics?.[k]?.label || k
    if (grp === 'format') return FORMAT_LABEL[k] || k
    return STYLE_LABEL[k] || k
  }
  const tot = (a?.platforms || []).reduce((s, x) => ({ views: s.views + (x.views || 0), likes: s.likes + (x.likes || 0) }), { views: 0, likes: 0 })
  const items = a ? Object.entries(a.groups[g] || {}).sort((x, y) => y[1].avg - x[1].avg) : []
  const maxAvg = Math.max(1, ...items.map(([, v]) => v.avg))

  return (
    <div className="page narrow">
      <div className="page-head">
        <div><h1>Статистика</h1><div className="hint">{a?.updated ? `Обновлено ${ago(a.updated)} · сама обновляется раз в 3 часа` : 'Просмотры с YouTube и Instagram'}</div></div>
        <Btn icon={IconRefresh} onClick={refresh}>Обновить</Btn>
      </div>

      {a === null ? <div className="skel" style={{ height: 300 }} /> : a.videos.length === 0 ? (
        <Empty icon={IconChartBar} title="Пока нет данных" text="Цифры появятся, когда ролики выйдут в YouTube или Instagram. Telegram и TikTok просмотры наружу не отдают" />
      ) : (
        <>
          <div className="stats">
            <div className="stat"><div className="stat-label">Просмотры</div><div className="stat-val">{fmtNum(tot.views)}</div><div className="hint">всего роликов: {a.videos.length}</div></div>
            <div className="stat"><div className="stat-label">Лайки</div><div className="stat-val">{fmtNum(tot.likes)}</div><div className="hint">{tot.views ? `${(tot.likes / tot.views * 100).toFixed(1)}% от просмотров` : '—'}</div></div>
            {(a.platforms || []).map((x) => (
              <div key={x.platform} className="stat"><div className="stat-label">{x.platform === 'youtube' ? 'YouTube' : 'Instagram'}</div><div className="stat-val">{fmtNum(x.views)}</div><div className="hint">роликов: {x.videos}</div></div>
            ))}
          </div>

          <Card title="Что заходит" sub="Средние просмотры на ролик. Автопилот чаще делает то, что выше">
            <Seg value={g} onChange={setG} options={GROUPS} />
            <div className="bars">
              {items.map(([k, v]) => (
                <div key={k} className="bar-row">
                  <div className="bar-top"><span>{label(g, k)}</span><b>{fmtNum(v.avg)}</b></div>
                  <div className="bar-track"><i style={{ width: `${(v.avg / maxAvg) * 100}%` }} /></div>
                  <span className="hint">роликов: {v.n}</span>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Лучшие ролики">
            <div className="top-list">
              {a.videos.slice(0, 20).map((v, i) => (
                <Link key={v.id} to={`/p/${v.id}`} className="top-item">
                  <span className="top-n">{i + 1}</span>
                  <span className="top-cover">{v.cover ? <img src={v.cover} alt="" /> : <IconMovie size={18} />}</span>
                  <span className="top-body">
                    <b>{v.title || v.idea || 'Ролик'}</b>
                    <span className="top-meta"><span><IconEye size={13} />{fmtNum(v.views)}</span><span><IconHeart size={13} />{fmtNum(v.likes)}</span><span><IconMessageCircle size={13} />{fmtNum(v.comments)}</span></span>
                  </span>
                </Link>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
