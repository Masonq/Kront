import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { IconCheck, IconX, IconAlertTriangle, IconLoader2 } from '@tabler/icons-react'
import { STATUS } from './api.js'

const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastHost({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((text, tone = 'ok') => {
    const id = Math.random()
    setItems((x) => [...x, { id, text, tone }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 3200)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.tone}`}>
            {t.tone === 'err' ? <IconAlertTriangle size={18} /> : <IconCheck size={18} />}
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export function Toggle({ value, onChange, label, hint, disabled }) {
  return (
    <label className={`toggle-row ${disabled ? 'dis' : ''}`}>
      <span className="toggle-text">
        <span className="toggle-label">{label}</span>
        {hint && <span className="hint">{hint}</span>}
      </span>
      <button type="button" className={`toggle ${value ? 'on' : ''}`} onClick={() => !disabled && onChange(!value)} aria-pressed={!!value}>
        <span />
      </button>
    </label>
  )
}

export function Seg({ value, onChange, options }) {
  return (
    <div className="seg">
      {options.map(([v, l]) => (
        <button type="button" key={v} className={value === v ? 'on' : ''} onClick={() => onChange(v)}>{l}</button>
      ))}
    </div>
  )
}

export function Chips({ value, onChange, options, multi, className = '' }) {
  const sel = multi ? new Set(value) : null
  return (
    <div className={`chips ${className}`}>
      {options.map(([v, l]) => {
        const on = multi ? sel.has(v) : value === v
        return (
          <button type="button" key={v} className={`chip ${on ? 'on' : ''}`} onClick={() => {
            if (!multi) return onChange(v)
            const n = new Set(sel)
            on ? n.delete(v) : n.add(v)
            onChange([...n])
          }}>{l}</button>
        )
      })}
    </div>
  )
}

export function Badge({ status, children }) {
  const s = STATUS[status] || { label: status, tone: 'muted' }
  return <span className={`badge ${s.tone}`}>{status === 'running' && <span className="pulse" />}{children || s.label}</span>
}

export function Bar({ value, tone }) {
  return (
    <div className={`bar ${tone || ''}`}><i style={{ width: `${Math.max(2, Math.min(100, value || 0))}%` }} /></div>
  )
}

export function Field({ label, hint, children, right }) {
  return (
    <div className="field">
      {(label || right) && <div className="field-head"><span className="field-label">{label}</span>{right}</div>}
      {children}
      {hint && <div className="hint">{hint}</div>}
    </div>
  )
}

export function Btn({ children, onClick, kind = 'ghost', icon: Icon, busy, disabled, type = 'button', small, wide, title }) {
  const [inner, setInner] = useState(false)
  const run = async (e) => {
    if (!onClick || busy || inner) return
    const r = onClick(e)
    if (r && r.then) {
      setInner(true)
      try { await r } finally { setInner(false) }
    }
  }
  const b = busy || inner
  return (
    <button type={type} title={title} className={`btn ${kind} ${small ? 'sm' : ''} ${wide ? 'wide' : ''}`} onClick={run} disabled={disabled || b}>
      {b ? <IconLoader2 size={small ? 16 : 18} className="spin" /> : Icon && <Icon size={small ? 16 : 18} stroke={2} />}
      {children && <span>{children}</span>}
    </button>
  )
}

export function Card({ title, sub, right, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && (
        <div className="card-head">
          <div><h3>{title}</h3>{sub && <div className="hint">{sub}</div>}</div>
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

export function Empty({ icon: Icon, title, text, action }) {
  return (
    <div className="empty">
      {Icon && <div className="empty-ico"><Icon size={28} /></div>}
      <div className="empty-title">{title}</div>
      {text && <div className="hint">{text}</div>}
      {action}
    </div>
  )
}

export function Modal({ open, onClose, title, children }) {
  const ref = useRef()
  useEffect(() => {
    if (!open) return
    const k = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', k); document.body.style.overflow = '' }
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="modal-bg" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" ref={ref}>
        <div className="modal-head"><h3>{title}</h3><button className="icon-btn" onClick={onClose}><IconX size={20} /></button></div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}

export function usePoll(fn, ms, deps = []) {
  useEffect(() => {
    let alive = true
    let t
    const tick = async () => {
      try { await fn() } catch { /* ignore */ }
      if (alive) t = setTimeout(tick, typeof ms === 'function' ? ms() : ms)
    }
    tick()
    return () => { alive = false; clearTimeout(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

export function AutoText({ value, className = '', minRows = 1, ...rest }) {
  const ref = useRef()
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = el.scrollHeight + 2 + 'px'
  }, [value])
  return <textarea ref={ref} rows={minRows} className={`input auto ${className}`} value={value || ''} {...rest} />
}

let _audio = null
export function VoicePick({ value, onChange, meta, disabled, compact }) {
  const [playing, setPlaying] = useState(false)
  const info = meta?.voice_info || {}
  const play = () => {
    if (_audio) { _audio.pause(); _audio = null }
    if (playing) { setPlaying(false); return }
    const url = (meta?.voice_preview || '').replace('{id}', value)
    _audio = new Audio(url)
    _audio.onended = () => setPlaying(false)
    _audio.onerror = () => setPlaying(false)
    _audio.play().then(() => setPlaying(true)).catch(() => setPlaying(false))
  }
  useEffect(() => () => { if (_audio) { _audio.pause(); _audio = null } }, [])
  return (
    <div className={`voice-pick ${compact ? 'compact' : ''}`}>
      <select className="input small" value={value || ''} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        <optgroup label="Мужские">{Object.entries(info).filter(([, v]) => v.g === 'm').map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</optgroup>
        <optgroup label="Женские">{Object.entries(info).filter(([, v]) => v.g === 'f').map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</optgroup>
        <optgroup label="Нейтральные">{Object.entries(info).filter(([, v]) => v.g === 'n').map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</optgroup>
      </select>
      <button type="button" className={`play-btn ${playing ? 'on' : ''}`} onClick={play} title="Послушать" aria-label="Послушать голос">
        {playing ? <svg viewBox="0 0 24 24" width="16" height="16"><rect x="6" y="5" width="4" height="14" rx="1" fill="currentColor" /><rect x="14" y="5" width="4" height="14" rx="1" fill="currentColor" /></svg>
          : <svg viewBox="0 0 24 24" width="16" height="16"><path d="M8 5v14l11-7z" fill="currentColor" /></svg>}
      </button>
    </div>
  )
}

export function fmtDate(ts) {
  const d = new Date(ts * 1000)
  return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', weekday: 'short' })
}
export function fmtTime(ts) {
  return new Date(ts * 1000).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })
}
export function toLocalInput(ts) {
  const d = new Date(ts * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export function fromLocalInput(v) {
  return Math.floor(new Date(v).getTime() / 1000)
}

export function fmtNum(n) {
  n = Number(n || 0)
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace('.0', '') + 'M'
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace('.0', '') + 'K'
  return String(n)
}

// Картинка героя: если это лист с 4 ракурсами — показываем первый (анфас)
export function Ava({ src, alt = '' }) {
  const [wide, setWide] = useState(false)
  if (wide) return <span className="ava-sheet" style={{ backgroundImage: `url(${src})` }} role="img" aria-label={alt} />
  return <img src={src} alt={alt} onLoad={(e) => setWide(e.currentTarget.naturalWidth > e.currentTarget.naturalHeight * 1.4)} />
}
