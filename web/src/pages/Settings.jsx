import React, { useEffect, useState } from 'react'
import { IconDeviceFloppy, IconPlayerPlay, IconLogout, IconBroadcast, IconPalette, IconChevronRight, IconStethoscope, IconCheck, IconX, IconLoader2, IconChartBar, IconThumbUp, IconThumbDown } from '@tabler/icons-react'
import { Link } from 'react-router-dom'
import { get, post, put, del, usd } from '../api.js'
import { Btn, Card, Field, Seg, Toggle, usePoll, useToast } from '../ui.jsx'

export default function Settings({ onLogout }) {
  const toast = useToast()
  const [s, setS] = useState(null)
  const [meta, setMeta] = useState(null)
  const [stats, setStats] = useState(null)
  const [dirty, setDirty] = useState({})
  const [check, setCheck] = useState(null)
  const [diag, setDiag] = useState(null)
  usePoll(async () => setDiag(await get('/diag')), () => (diag?.running ? 2500 : 30000), [])
  useEffect(() => {
    get('/settings').then(setS)
    get('/meta').then(setMeta)
    get('/stats').then(setStats).catch(() => {})
  }, [])
  if (!s || !meta) return <div className="page narrow"><div className="skel" style={{ height: 400 }} /></div>
  const set = (k) => (v) => { setS((x) => ({ ...x, [k]: v })); setDirty((d) => ({ ...d, [k]: true })) }
  const save = async () => {
    const body = {}
    Object.keys(dirty).forEach((k) => { body[k] = s[k] })
    try { await put('/settings', body); setDirty({}); toast('Сохранено'); if ('mock' in body) window.location.reload(); get('/stats').then(setStats).catch(() => {}) } catch (e) { toast(e.message, 'err') }
  }
  const max = Math.max(0.01, ...(stats?.series || []).map((x) => x.usd))

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Настройки</h1><div className="hint">Ключи, модели и расходы</div></div></div>

      <div className="links">
        <Link to="/channels" className="link-tile"><span className="lt-ico tg"><IconBroadcast size={20} /></span><span><b>Каналы</b><span className="hint">Telegram, YouTube, Instagram, TikTok</span></span><IconChevronRight size={18} /></Link>
        <Link to="/stats" className="link-tile"><span className="lt-ico st"><IconChartBar size={20} /></span><span><b>Статистика</b><span className="hint">Просмотры, лучшие ролики и рубрики</span></span><IconChevronRight size={18} /></Link>
        <Link to="/brand" className="link-tile"><span className="lt-ico br"><IconPalette size={20} /></span><span><b>Бренд и музыка</b><span className="hint">Логотип, водяной знак, треки</span></span><IconChevronRight size={18} /></Link>
      </div>

      <Card title="Диагностика" sub="Каждая модель делает маленький тест. ≈ $0.35, пара минут">
        <Btn kind={diag?.running ? 'ghost' : 'primary'} icon={IconStethoscope} busy={diag?.running} onClick={async () => { try { setDiag(await post('/diag')) } catch (e) { toast(e.message, 'err') } }}>
          {diag?.running ? 'Проверяю…' : 'Проверить все модели'}
        </Btn>
        {diag?.steps && (
          <div className="diag">
            {diag.steps.map((st) => (
              <div key={st.id} className={`diag-row ${st.status}`}>
                <span className="diag-ico">{st.status === 'ok' ? <IconCheck size={15} stroke={3} /> : st.status === 'fail' ? <IconX size={15} stroke={3} /> : st.status === 'running' ? <IconLoader2 size={15} className="spin" /> : <span className="dot" />}</span>
                <div className="diag-body">
                  <div className="diag-top"><b>{st.name}</b>{st.sec > 0 && <span className="hint">{st.sec} с</span>}</div>
                  {st.msg && <span className={`diag-msg ${st.status}`}>{st.msg}</span>}
                  {st.url && st.kind === 'img' && <img className="diag-media" src={st.url} alt="" />}
                  {st.url && st.kind === 'video' && <video className="diag-media" src={st.url} controls playsInline preload="none" />}
                  {st.url && st.kind === 'audio' && <audio src={st.url} controls preload="none" />}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Качество по умолчанию">
        <Toggle value={s.auto_qa === '1'} onChange={(v) => set('auto_qa')(v ? '1' : '0')} label="ИИ ищет брак в картинках и видео" hint="Лишний текст, кривые лица — переделывается сам один раз, до дорогого видео. ≈ 1 цент за проверку" />
        <Field label="Новые ролики">
          <Seg value={s.default_quality} onChange={set('default_quality')} options={[['draft', 'Черновик — дёшево'], ['final', 'Сразу финал']]} />
        </Field>
        <Field label="Голоса в диалогах">
          <Seg value={s.dialog_voices} onChange={set('dialog_voices')} options={[['fixed', 'Свои голоса'], ['veo', 'Озвучка ИИ-видео']]} />
        </Field>
        <Field label="Качество говорящих сцен">
          <Seg value={s.talk_resolution} onChange={set('talk_resolution')} options={[['480p', '480p · дешевле'], ['720p', '720p']]} />
        </Field>
        <Toggle value={(s.fx_default || 'on') === 'on'} onChange={(v) => set('fx_default')(v ? 'on' : 'off')} label="Эффекты в новых роликах" hint="Камера приближается на смешном моменте, звуки. Выключаются в каждом ролике бесплатно" />
        <Field label="Исторические факты" hint="Картинки с движением: видео только в 2 главных сценах, остальное — плавные наезды. В 3–4 раза дешевле">
          <Seg value={s.fact_mode || 'kenburns'} onChange={set('fact_mode')} options={[['kenburns', 'Картинки с движением'], ['veo', 'Всё видео']]} />
        </Field>
        <Field label="Музыка">
          <Seg value={s.music_default} onChange={set('music_default')} options={[['ai', 'ИИ-трек'], ['off', 'Без музыки']]} />
        </Field>
      </Card>

      <Card title="Расходы" sub={`Баланс Kie: ${stats?.balance_usd != null ? usd(stats.balance_usd) : '—'}${stats?.or_error === 'kie' ? '' : ` · OpenRouter: ${stats?.or_balance != null ? usd(stats.or_balance) : '—'}`}`}>
        <div className="spend">
          <div><span className="hint">Сегодня</span><b>{stats ? usd(stats.today.usd) : '…'}</b></div>
          <div><span className="hint">7 дней</span><b>{stats ? usd(stats.week.usd) : '…'}</b></div>
          <div><span className="hint">30 дней</span><b>{stats ? usd(stats.month.usd) : '…'}</b></div>
        </div>
        {stats && (
          <div className="chart">
            {stats.series.map((x) => (
              <div key={x.ts} className="chart-col" title={`${new Date(x.ts * 1000).toLocaleDateString('ru-RU')}: ${usd(x.usd)}, роликов ${x.videos}`}>
                <div className="chart-bar"><i style={{ height: `${(x.usd / max) * 100}%` }} /></div>
                <span>{new Date((x.ts - 1) * 1000).getDate()}</span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Ключи API" sub="Хранятся только на твоём сервере">
        <Field label="Kie.ai" hint="Сценарии, картинки, видео и озвучка. kie.ai → API Keys">
          <input className="input mono" value={s.kie_key} onChange={(e) => set('kie_key')(e.target.value)} placeholder="Вставь ключ" autoComplete="off" />
        </Field>
        {s.llm_provider === 'openrouter' && (
          <Field label="OpenRouter" hint="openrouter.ai → Keys">
            <input className="input mono" value={s.openrouter_key} onChange={(e) => set('openrouter_key')(e.target.value)} placeholder="sk-or-…" autoComplete="off" />
          </Field>
        )}
      </Card>

      <Card title="Проверка" sub="Проверит ключ Kie и ответ сценариста (≈ 1 цент)">
        <Btn icon={IconPlayerPlay} onClick={async () => { try { const r = await post('/check'); setCheck(r) } catch (e) { toast(e.message, 'err') } }}>Проверить ключи</Btn>
        {check && (
          <div className="check">
            <div><span className="hint">Kie</span><span className={check.kie.startsWith('ок') ? 'ok' : 'bad'}>{check.kie}</span></div>
            <div><span className="hint">Сценарист</span><span className={check.llm.startsWith('ок') ? 'ok' : 'bad'}>{check.llm}</span></div>
          </div>
        )}
      </Card>

      <Card title="Модели">
        <Field label="Кто пишет сценарии" hint={s.llm_provider === 'kie' ? 'Списывается с баланса Kie — отдельный ключ не нужен' : 'Нужен ключ и баланс OpenRouter'}>
          <Seg value={s.llm_provider} onChange={set('llm_provider')} options={[['kie', 'Через Kie'], ['openrouter', 'OpenRouter']]} />
        </Field>
        {s.llm_provider === 'kie' ? (
          <Field label="Модель сценариста">
            <select className="input" value={s.kie_llm_model} onChange={(e) => set('kie_llm_model')(e.target.value)}>
              {Object.entries(meta.kie_llm_models).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </Field>
        ) : (
          <Field label="Модель OpenRouter" hint="Например anthropic/claude-sonnet-4.5">
            <input className="input mono" value={s.llm_model} onChange={(e) => set('llm_model')(e.target.value)} />
          </Field>
        )}
        <Field label="Картинки">
          <select className="input" value={s.image_model} onChange={(e) => set('image_model')(e.target.value)}>
            {Object.entries(meta.image_models).map(([k, m]) => <option key={k} value={k}>{m.label} — {usd(m.credits * 0.005)} за картинку</option>)}
          </select>
        </Field>
        <Field label="Видео по умолчанию">
          <select className="input" value={s.video_model} onChange={(e) => set('video_model')(e.target.value)}>
            {Object.entries(meta.video_models).map(([k, m]) => <option key={k} value={k}>{m.label} — ≈ {usd(m.credits * 0.005)} за сцену</option>)}
          </select>
        </Field>
        <Field label="«Повтори движение»" hint="Модель переноса движения из видео-образца на героя">
          <Seg value={s.motion_model || 'kling-2.6/motion-control'} onChange={set('motion_model')} options={Object.entries(meta.motion_models || {}).map(([k, l]) => [k, l])} />
        </Field>
        <Field label="Качество видео"><Seg value={s.resolution} onChange={set('resolution')} options={[['720p', '720p'], ['1080p', '1080p']]} /></Field>
        <Field label="Голос рассказчика (факты)" right={<a className="link-btn" href={`https://static.aiquickdraw.com/elevenlabs/voice/${s.narrator_voice}.mp3`} target="_blank" rel="noreferrer"><IconPlayerPlay size={15} />Послушать</a>}>
          <select className="input" value={s.narrator_voice} onChange={(e) => set('narrator_voice')(e.target.value)}>
            {Object.entries(meta.voices).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
      </Card>

      <HumorCard />

      <Card title="Скачивание по ссылке" sub="Reels, TikTok и Shorts для «По образцу» и «Повтори движение»">
        <Field label="Cookies Instagram" hint="Нужны, если Instagram просит вход. В браузере на компьютере войди в Instagram, расширением «Get cookies.txt LOCALLY» выгрузи cookies для instagram.com и вставь сюда весь текст. Лучше с запасного аккаунта">
          <textarea className="input small" rows={3} value={s.ig_cookies || ''} onChange={(e) => set('ig_cookies')(e.target.value.replace(/^•+/, ''))} placeholder="# Netscape HTTP Cookie File …" />
        </Field>
      </Card>

      <Card title="Доступ">
        <Field label="Адрес панели" hint="Нужен, чтобы Kie и Instagram могли забрать картинки и ролики">
          <input className="input mono" value={s.public_url} onChange={(e) => set('public_url')(e.target.value)} placeholder="https://…" />
        </Field>
        <Field label="Новый пароль"><input className="input" type="password" value={dirty.password ? s.password : ''} onChange={(e) => set('password')(e.target.value)} placeholder="Оставь пустым, чтобы не менять" /></Field>
        <Toggle value={s.mock === '1'} onChange={(v) => set('mock')(v ? '1' : '0')} label="Тестовый режим" hint="Без запросов к ИИ: цветные заглушки вместо картинок и видео. Бесплатно, для проверки" />
        <Btn kind="ghost" icon={IconLogout} onClick={onLogout}>Выйти</Btn>
      </Card>

      {Object.keys(dirty).length > 0 && <div className="sticky-save"><span className="hint">Есть изменения</span><Btn kind="primary" icon={IconDeviceFloppy} onClick={save}>Сохранить</Btn></div>}
    </div>
  )
}

function HumorCard() {
  const [list, setList] = React.useState(null)
  const load = () => get('/humor').then(setList).catch(() => setList([]))
  React.useEffect(() => { load() }, [])
  if (!list) return null
  return (
    <Card title="Мой юмор" sub={list.length ? 'Что ты оценил — ИИ берёт это за эталон смешного. Оценивай идеи и готовые ролики пальцем вверх или вниз и готовых роликах' : 'Пока пусто. Оценивай идеи и готовые ролики пальцем вверх или вниз и готовых роликах — ИИ начнёт писать в твоём вкусе'}>
      {list.slice(0, 30).map((h) => (
        <div key={h.id} className="humor-row">
          <span className={`humor-v ${h.vote > 0 ? 'good' : 'bad'}`}>{h.vote > 0 ? <IconThumbUp size={15} /> : <IconThumbDown size={15} />}</span>
          <span className="humor-t">{h.text}</span>
          <button className="icon-btn sm" onClick={async () => { await del(`/humor/${h.id}`); load() }} aria-label="Убрать"><IconX size={15} /></button>
        </div>
      ))}
    </Card>
  )
}
