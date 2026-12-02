import React, { useState } from 'react'
import { post } from '../api.js'
import { Btn } from '../ui.jsx'

export default function Login({ setup, onDone }) {
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')
  const [err, setErr] = useState('')
  const submit = async (e) => {
    e?.preventDefault()
    setErr('')
    try {
      if (setup) {
        if (pw !== pw2) return setErr('Пароли не совпадают')
        await post('/setup', { password: pw })
      } else await post('/login', { password: pw })
      onDone()
    } catch (x) { setErr(x.message) }
  }
  return (
    <div className="login">
      <form className="login-card" onSubmit={submit}>
        <div className="logo big"><span className="logo-mark"><svg viewBox="0 0 24 24" width="22" height="22"><path d="M8 5v14l11-7z" fill="currentColor" /></svg></span><span>Kadro</span></div>
        <p className="hint center">{setup ? 'Первый вход: придумай пароль для панели' : 'Студия роликов. Вход для владельца'}</p>
        <input className="input" type="password" placeholder="Пароль" value={pw} onChange={(e) => setPw(e.target.value)} autoFocus />
        {setup && <input className="input" type="password" placeholder="Повтори пароль" value={pw2} onChange={(e) => setPw2(e.target.value)} />}
        {err && <div className="err">{err}</div>}
        <Btn kind="primary" type="submit" wide>{setup ? 'Сохранить и войти' : 'Войти'}</Btn>
      </form>
    </div>
  )
}
