import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { IconBrandTelegram, IconBrandYoutube, IconBrandInstagram, IconBrandTiktok, IconCheck, IconPlugConnected, IconUnlink, IconCopy, IconExternalLink, IconInfoCircle } from '@tabler/icons-react'
import { get, post, put } from '../api.js'
import { Btn, Field, Seg, Toggle, useToast } from '../ui.jsx'

function Steps({ children }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="steps">
      <button className="link-btn" onClick={() => setOpen(!open)}><IconInfoCircle size={16} />{open ? 'Скрыть инструкцию' : 'Как подключить'}</button>
      {open && <ol>{children}</ol>}
    </div>
  )
}

function Secret({ label, value, onChange, placeholder }) {
  return <Field label={label}><input className="input mono" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} autoComplete="off" /></Field>
}

export default function Channels() {
  const toast = useToast()
  const [q] = useSearchParams()
  const [ch, setCh] = useState(null)
  const [s, setS] = useState(null)
  const [ytPaste, setYtPaste] = useState('')
  const [igToken, setIgToken] = useState('')
  const load = async () => { setCh(await get('/channels')); setS(await get('/settings')) }
  useEffect(() => {
    load()
    if (q.get('tiktok') === 'ok') toast('TikTok подключён')
    if (q.get('tiktok') === 'error') toast('TikTok: не удалось подключить', 'err')
  }, [])
  if (!ch || !s) return <div className="page narrow"><div className="skel" style={{ height: 400 }} /></div>

  const set = (k) => (v) => setS((x) => ({ ...x, [k]: v }))
  const save = async (keys, msg = 'Сохранено') => {
    const body = {}
    keys.forEach((k) => { body[k] = s[k] })
    try { await put('/settings', body); toast(msg); await load() } catch (e) { toast(e.message, 'err') }
  }
  const targets = new Set(ch.targets)
  const toggleTarget = async (k, v) => {
    const n = new Set(targets)
    v ? n.add(k) : n.delete(k)
    await put('/settings', { publish_targets: [...n].join(',') })
    load()
  }
  const disconnect = (k) => async () => { await post(`/channels/${k}/disconnect`); toast('Отключено'); load() }
  const copy = (t) => { navigator.clipboard?.writeText(t); toast('Скопировано') }

  const Head = ({ k, icon: I, title, ok, sub }) => (
    <div className="ch-head">
      <span className={`ch-ico ${k}`}><I size={22} /></span>
      <div className="ch-title"><b>{title}</b><span className="hint">{sub}</span></div>
      {ok ? <span className="astate green"><IconCheck size={13} />подключён</span> : <span className="astate muted">не подключён</span>}
    </div>
  )

  return (
    <div className="page narrow">
      <div className="page-head"><div><h1>Каналы</h1><div className="hint">Куда публиковать готовые ролики</div></div></div>

      <section className="card">
        <Head k="telegram" icon={IconBrandTelegram} title="Telegram" ok={ch.telegram.ok} sub="Видео в канал или группу" />
        <Steps>
          <li>Создай бота у @BotFather и скопируй токен</li>
          <li>Добавь бота в свой канал администратором с правом публикации</li>
          <li>Впиши адрес канала, например <code>@my_channel</code>. Несколько — через запятую</li>
        </Steps>
        <Secret label="Токен бота" value={s.tg_bot_token} onChange={set('tg_bot_token')} placeholder="123456:ABC…" />
        <Field label="Каналы"><input className="input" value={s.tg_chat_ids} onChange={(e) => set('tg_chat_ids')(e.target.value)} placeholder="@my_channel" /></Field>
        <div className="row-gap">
          <Btn kind="primary" onClick={() => save(['tg_bot_token', 'tg_chat_ids'])}>Сохранить</Btn>
          {ch.telegram.ok && <Btn onClick={async () => { const r = await post('/channels/telegram/test'); r.forEach((x) => toast(`${x.chat}: ${x.ok ? x.title : x.title || 'нет доступа'}`, x.ok ? 'ok' : 'err')) }}>Проверить</Btn>}
        </div>
        {ch.telegram.ok && <Toggle value={targets.has('telegram')} onChange={(v) => toggleTarget('telegram', v)} label="Публиковать сюда" />}
      </section>

      <section className="card">
        <Head k="youtube" icon={IconBrandYoutube} title="YouTube Shorts" ok={ch.youtube.ok} sub={ch.youtube.name || 'Вертикальные ролики до 3 минут'} />
        <Steps>
          <li>Открой <a href="https://console.cloud.google.com/" target="_blank" rel="noreferrer">Google Cloud Console</a>, создай проект</li>
          <li>«APIs & Services» → «Library» → включи <b>YouTube Data API v3</b></li>
          <li>«OAuth consent screen»: тип External, заполни название и почту, потом нажми <b>Publish app</b> — иначе вход слетает каждые 7 дней</li>
          <li>«Credentials» → «Create credentials» → «OAuth client ID» → тип <b>Desktop app</b>. Скопируй Client ID и Client secret сюда</li>
          <li>Нажми «Войти через Google», выбери канал. В конце откроется пустая страница localhost — скопируй её адрес целиком и вставь в поле ниже</li>
          <li>Пока Google не проверит проект, ролики через API выходят как «Доступ ограничен». Чтобы публиковались открыто, подай бесплатную заявку на аудит: <a href="https://support.google.com/youtube/contact/yt_api_form" target="_blank" rel="noreferrer">форма YouTube API</a></li>
        </Steps>
        <Secret label="Client ID" value={s.yt_client_id} onChange={set('yt_client_id')} placeholder="….apps.googleusercontent.com" />
        <Secret label="Client secret" value={s.yt_client_secret} onChange={set('yt_client_secret')} placeholder="GOCSPX-…" />
        <div className="row-gap">
          <Btn onClick={() => save(['yt_client_id', 'yt_client_secret'])}>Сохранить</Btn>
          {ch.youtube.has_client && <Btn kind="primary" icon={IconExternalLink} onClick={async () => { const r = await get('/channels/youtube/url'); window.open(r.url, '_blank') }}>Войти через Google</Btn>}
        </div>
        {ch.youtube.has_client && !ch.youtube.ok && (
          <Field label="Адрес страницы после входа" hint="Начинается с http://localhost/?code=…">
            <div className="row-gap">
              <input className="input mono" value={ytPaste} onChange={(e) => setYtPaste(e.target.value)} placeholder="http://localhost/?code=…" />
              <Btn kind="primary" icon={IconPlugConnected} onClick={async () => { try { const r = await post('/channels/youtube/code', { url: ytPaste }); toast(`YouTube: ${r.name || 'подключён'}`); setYtPaste(''); load() } catch (e) { toast(e.message, 'err') } }}>Подключить</Btn>
            </div>
          </Field>
        )}
        {ch.youtube.ok && (
          <>
            <Field label="Видимость"><Seg value={s.yt_privacy} onChange={(v) => { set('yt_privacy')(v); put('/settings', { yt_privacy: v }).then(() => toast('Сохранено')) }} options={[['public', 'Открытый'], ['unlisted', 'По ссылке'], ['private', 'Закрытый']]} /></Field>
            <Toggle value={targets.has('youtube')} onChange={(v) => toggleTarget('youtube', v)} label="Публиковать сюда" />
            <Btn small kind="ghost danger" icon={IconUnlink} onClick={disconnect('youtube')}>Отключить</Btn>
          </>
        )}
      </section>

      <section className="card">
        <Head k="instagram" icon={IconBrandInstagram} title="Instagram Reels" ok={ch.instagram.ok} sub={ch.instagram.username ? '@' + ch.instagram.username : 'Нужен профессиональный аккаунт'} />
        <Steps>
          <li>В Instagram переключи аккаунт на профессиональный (Автор или Бизнес)</li>
          <li>На <a href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">developers.facebook.com</a> создай приложение, сценарий — «Управление сообщениями и контентом в Instagram»</li>
          <li>«API setup with Instagram login» → «Add account» → войди в свой Instagram</li>
          <li>Нажми «Generate token» напротив аккаунта и вставь токен сюда. Дальше он продлевается сам</li>
        </Steps>
        {!ch.instagram.ok ? (
          <Field label="Токен доступа">
            <div className="row-gap">
              <input className="input mono" value={igToken} onChange={(e) => setIgToken(e.target.value)} placeholder="IGAA…" />
              <Btn kind="primary" icon={IconPlugConnected} onClick={async () => { try { const r = await post('/channels/instagram', { token: igToken }); toast(`Instagram: @${r.username}`); setIgToken(''); load() } catch (e) { toast(e.message, 'err') } }}>Подключить</Btn>
            </div>
          </Field>
        ) : (
          <>
            <Toggle value={targets.has('instagram')} onChange={(v) => toggleTarget('instagram', v)} label="Публиковать сюда" />
            <Btn small kind="ghost danger" icon={IconUnlink} onClick={disconnect('instagram')}>Отключить</Btn>
          </>
        )}
      </section>

      <section className="card">
        <Head k="tiktok" icon={IconBrandTiktok} title="TikTok" ok={ch.tiktok.ok} sub={s.tt_mode === 'direct' ? 'Сразу в профиль' : 'В черновики — публикуешь одним нажатием'} />
        <Steps>
          <li>На <a href="https://developers.tiktok.com/" target="_blank" rel="noreferrer">developers.tiktok.com</a> создай приложение, добавь продукты <b>Login Kit</b> и <b>Content Posting API</b> (включи Direct Post)</li>
          <li>В Login Kit добавь адрес возврата: <code className="copy" onClick={() => copy(ch.tiktok.redirect)}>{ch.tiktok.redirect}<IconCopy size={13} /></code></li>
          <li>Скопируй Client key и Client secret сюда и нажми «Войти через TikTok»</li>
          <li>До проверки приложения TikTok разрешает только черновики или посты «Только я». Режим «Черновик»: ролик приходит во «Входящие» TikTok, публикуешь одним нажатием. После одобрения переключи на «Сразу»</li>
        </Steps>
        <Secret label="Client key" value={s.tt_client_key} onChange={set('tt_client_key')} placeholder="aw…" />
        <Secret label="Client secret" value={s.tt_client_secret} onChange={set('tt_client_secret')} placeholder="" />
        <div className="row-gap">
          <Btn onClick={() => save(['tt_client_key', 'tt_client_secret'])}>Сохранить</Btn>
          {ch.tiktok.has_client && <a className="btn primary" href="/api/oauth/tiktok/start"><IconExternalLink size={18} /><span>{ch.tiktok.ok ? 'Переподключить' : 'Войти через TikTok'}</span></a>}
        </div>
        <Field label="Режим"><Seg value={s.tt_mode} onChange={(v) => { set('tt_mode')(v); put('/settings', { tt_mode: v }).then(() => toast('Сохранено')) }} options={[['draft', 'Черновик'], ['direct', 'Сразу в профиль']]} /></Field>
        {ch.tiktok.ok && (
          <>
            <Toggle value={targets.has('tiktok')} onChange={(v) => toggleTarget('tiktok', v)} label="Публиковать сюда" />
            <Btn small kind="ghost danger" icon={IconUnlink} onClick={disconnect('tiktok')}>Отключить</Btn>
          </>
        )}
      </section>
    </div>
  )
}
