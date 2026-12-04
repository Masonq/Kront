export async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', headers: {}, credentials: 'same-origin' }
  if (opts.body instanceof FormData) init.body = opts.body
  else if (opts.body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(opts.body)
  }
  const r = await fetch('/api' + path, init)
  if (r.status === 401 && !path.startsWith('/login')) {
    window.dispatchEvent(new Event('kadro:auth'))
    throw new Error('Нужно войти')
  }
  let data = null
  try { data = await r.json() } catch { /* empty */ }
  if (!r.ok) throw new Error((data && data.detail) || `Ошибка ${r.status}`)
  return data
}

export const get = (p) => api(p)
export const post = (p, body = {}) => api(p, { method: 'POST', body })
export const put = (p, body = {}) => api(p, { method: 'PUT', body })
export const del = (p) => api(p, { method: 'DELETE' })

export const STATUS = {
  queued: { label: 'В очереди', tone: 'muted' },
  running: { label: 'Генерируется', tone: 'blue' },
  review: { label: 'Ждёт проверки', tone: 'amber' },
  done: { label: 'Готов', tone: 'green' },
  failed: { label: 'Ошибка', tone: 'red' },
  stopped: { label: 'Остановлен', tone: 'muted' },
}

export const STAGES = [
  ['script', 'Сценарий'],
  ['characters', 'Герои'],
  ['frames', 'Кадры'],
  ['voice', 'Озвучка'],
  ['animate', 'Оживление'],
  ['render', 'Склейка'],
  ['done', 'Готово'],
]

export const FORMAT_LABEL = { meme: 'Мем-сцена', dialog: 'Мультик-диалог', fact: 'Исторический факт', motion: 'Повтори движение' }
export const STYLE_LABEL = { photo: 'Фотореализм', pixar: '3D-мультфильм', cartoon2d: '2D-мультик' }

export const usd = (v) => (v == null ? '—' : `$${Number(v).toFixed(2)}`)
export const ago = (ts) => {
  const s = Date.now() / 1000 - ts
  if (s < 60) return 'только что'
  if (s < 3600) return `${Math.floor(s / 60)} мин назад`
  if (s < 86400) return `${Math.floor(s / 3600)} ч назад`
  const d = new Date(ts * 1000)
  return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' })
}
