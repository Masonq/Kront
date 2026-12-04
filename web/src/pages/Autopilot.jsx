import React, { useEffect, useState } from 'react'
import { IconRobot, IconDeviceFloppy } from '@tabler/icons-react'
import { get, put, usd } from '../api.js'
import { Btn, Card, Chips, Field, Toggle, useToast } from '../ui.jsx'

const HOURS = Array.from({ length: 24 }, (_, h) => [String(h), `${String(h).padStart(2, '0')}:00`])

export default function Autopilot() {
  const toast = useToast()
  const [s, setS] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [stats, setStats] = useState(null)
  const [meta, setMeta] = useState(null)
  useEffect(() => { get('/settings').then(setS); get('/stats').then(setStats).catch(() => {}); get('/meta').then(setMeta) }, [])
  if (!s) return <div className="page narrow"><div className="skel" style={{ height: 300 }} /></div>

  const set = (k, v) => { setS((x) => ({ ...x, [k]: v })); setDirty(true) }
  const list = (k) => (s[k] || '').split(',').filter(Boolean)
  const save = async (patch) => {
    const body = patch || {
      autopilot: s.autopilot, autopilot_hours: s.autopilot_hours, autopilot_formats: s.autopilot_formats,
      autopilot_styles: s.autopilot_styles, autopilot_langs: s.autopilot_langs, autopilot_topics: s.autopilot_topics,
      autopilot_publish: s.autopilot_publish, daily_budget_credits: s.daily_budget_credits,
      autopilot_rubrics: s.autopilot_rubrics, autopilot_cast: s.autopilot_cast, autopilot_learn: s.autopilot_learn, autopilot_trends: s.autopilot_trends, autopilot_series: s.autopilot_series, autopilot_refs: s.autopilot_refs,
    }
    await put('/settings', body)
    setDirty(false)
    toast('Сохранено')
  }
  const on = s.autopilot === '1'
  const hours = list('autopilot_hours')
  const budgetUsd = (Number(s.daily_budget_credits) || 0) * 0.005

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Автопилот</h1><div className="hint">Сам придумывает, делает и публикует ролики по расписанию</div></div></div>

      <div className={`hero-toggle ${on ? 'on' : ''}`}>
        <div className="hero-ico"><IconRobot size={28} /></div>
        <div className="hero-text">
          <b>{on ? 'Автопилот включён' : 'Автопилот выключен'}</b>
          <span className="hint">{on ? `${hours.length} ${hours.length === 1 ? 'ролик' : hours.length < 5 ? 'ролика' : 'роликов'} в день · бюджет ${usd(budgetUsd)}` : 'Включи — и ролики будут выходить сами'}</span>
        </div>
        <button className={`toggle big ${on ? 'on' : ''}`} onClick={() => { const v = on ? '0' : '1'; setS((x) => ({ ...x, autopilot: v })); save({ autopilot: v }) }}><span /></button>
      </div>

      <Card title="Когда выпускать" sub="Каждое выбранное время — один новый ролик (время Белграда)">
        <Chips multi className="hours" value={hours} onChange={(v) => set('autopilot_hours', v.sort((a, b) => a - b).join(','))} options={HOURS} />
      </Card>

      <Card title="Что делать" sub="Каждый раз выбирается случайно из отмеченного">
        <Field label="Форматы"><Chips multi value={list('autopilot_formats')} onChange={(v) => set('autopilot_formats', v.join(','))} options={[['meme', 'Мем-сцена'], ['dialog', 'Мультик-диалог'], ['fact', 'Исторический факт']]} /></Field>
        <Field label="Стили"><Chips multi value={list('autopilot_styles')} onChange={(v) => set('autopilot_styles', v.join(','))} options={[['photo', 'Фотореализм'], ['pixar', '3D-мультфильм'], ['cartoon2d', '2D-мультик']]} /></Field>
        <Field label="Языки"><Chips multi value={list('autopilot_langs')} onChange={(v) => set('autopilot_langs', v.join(','))} options={[['ru', 'Русский'], ['en', 'English']]} /></Field>
        {meta && (
          <Field label="Рубрики" hint="Чаще всего ролик выйдет в одной из отмеченных рубрик — так канал узнаваем. Пусто — без рубрик">
            <Chips multi value={list('autopilot_rubrics')} onChange={(v) => set('autopilot_rubrics', v.join(','))} options={Object.entries(meta.rubrics).map(([k, r]) => [k, r.label])} />
          </Field>
        )}
        <Toggle value={s.autopilot_cast === '1'} onChange={(v) => set('autopilot_cast', v ? '1' : '0')} label="Звать героев из труппы" hint="В диалогах часто будут играть твои постоянные герои — получаются сериалы" />
        <Toggle value={s.autopilot_series !== '0'} onChange={(v) => set('autopilot_series', v ? '1' : '0')} label="Выпускать серии сериалов" hint="Половина слотов — следующая серия одного из сериалов (вкладка «Сериалы» в «Студии»)" />
        <Toggle value={s.autopilot_refs !== '0'} onChange={(v) => set('autopilot_refs', v ? '1' : '0')} label="Делать по моим хитам" hint="Половина роликов — в подаче твоих образцов (что ты загружал в «По образцу»), но с новой шуткой" />
        <Toggle value={s.autopilot_trends !== '0'} onChange={(v) => set('autopilot_trends', v ? '1' : '0')} label="Темы из того, что сейчас в ходу" hint="Популярное на Пикабу, свежие мемы, праздники, «в этот день в истории»" />
        <Toggle value={s.autopilot_learn !== '0'} onChange={(v) => set('autopilot_learn', v ? '1' : '0')} label="Учиться на просмотрах" hint="Чаще делает те рубрики, стили и форматы, что набирают больше просмотров (когда наберётся статистика)" />
        <Field label="Темы" hint="По одной на строку. Пусто — любые темы. ИИ оценивает идеи и берёт самую сильную, не повторяясь">
          <textarea className="input" rows={4} value={s.autopilot_topics} onChange={(e) => set('autopilot_topics', e.target.value)} placeholder={'животные ведут себя как люди\nофис и начальник\nтайны истории'} />
        </Field>
      </Card>

      <Card title="Публикация и деньги">
        <Toggle value={s.autopilot_publish === '1'} onChange={(v) => set('autopilot_publish', v ? '1' : '0')} label="Публиковать сразу во все каналы" hint="Выключи — ролики будут копиться в «Роликах» для ручной проверки" />
        <Field label="Дневной лимит" hint={`Если за сутки потрачено больше — автопилот пропустит слот. Сегодня: ${stats ? usd(stats.today.usd) : '…'}`}>
          <div className="input-suffix">
            <span className="pre">$</span>
            <input className="input" inputMode="decimal" value={budgetUsd ? String(Math.round(budgetUsd * 100) / 100) : ''} onChange={(e) => set('daily_budget_credits', String(Math.round((parseFloat(e.target.value.replace(',', '.')) || 0) / 0.005)))} />
            <span className="suf">в день</span>
          </div>
        </Field>
      </Card>

      {dirty && <div className="sticky-save"><span className="hint">Есть изменения</span><Btn kind="primary" icon={IconDeviceFloppy} onClick={() => save()}>Сохранить</Btn></div>}
    </div>
  )
}
