import React, { Suspense, lazy, useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { IconMovie, IconPlus, IconRobot, IconBroadcast, IconPalette, IconSettings, IconLogout, IconCalendarEvent, IconUsers, IconChartBar } from '@tabler/icons-react'
import { get, post, put } from './api.js'
import { ToastHost } from './ui.jsx'
import Login from './pages/Login.jsx'
import Home from './pages/Home.jsx'

const NewVideo = lazy(() => import('./pages/New.jsx'))
const Project = lazy(() => import('./pages/Project.jsx'))
const Autopilot = lazy(() => import('./pages/Autopilot.jsx'))
const Channels = lazy(() => import('./pages/Channels.jsx'))
const Brand = lazy(() => import('./pages/Brand.jsx'))
const Settings = lazy(() => import('./pages/Settings.jsx'))
const Cast = lazy(() => import('./pages/Cast.jsx'))
const Calendar = lazy(() => import('./pages/Calendar.jsx'))
const Stats = lazy(() => import('./pages/Stats.jsx'))

const NAV = [
  ['/', 'Ролики', IconMovie],
  ['/calendar', 'Календарь', IconCalendarEvent],
  ['/new', 'Создать', IconPlus],
  ['/cast', 'Студия', IconUsers],
  ['/autopilot', 'Автопилот', IconRobot],
]
const SIDE = [
  ['/', 'Ролики', IconMovie],
  ['/new', 'Создать', IconPlus],
  ['/calendar', 'Календарь', IconCalendarEvent],
  ['/cast', 'Студия', IconUsers],
  ['/autopilot', 'Автопилот', IconRobot],
  ['/stats', 'Статистика', IconChartBar],
  ['/channels', 'Каналы', IconBroadcast],
  ['/brand', 'Бренд и музыка', IconPalette],
]

function Logo() {
  return (
    <div className="logo">
      <span className="logo-mark"><svg viewBox="0 0 24 24" width="16" height="16"><path d="M8 5v14l11-7z" fill="currentColor" /></svg></span>
      <span>Kadro</span>
    </div>
  )
}

export default function App() {
  const [auth, setAuth] = useState(null)
  const loc = useLocation()
  const nav = useNavigate()

  const check = () => get('/state').then(setAuth).catch(() => setAuth({ authed: false, setup: false }))
  useEffect(() => {
    check()
    const h = () => setAuth((a) => ({ ...(a || {}), authed: false }))
    window.addEventListener('kadro:auth', h)
    return () => window.removeEventListener('kadro:auth', h)
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [loc.pathname])

  if (!auth) return <div className="boot"><Logo /></div>
  if (!auth.authed) return <ToastHost><Login setup={auth.setup} onDone={check} /></ToastHost>

  const logout = async () => { await post('/logout'); check() }

  return (
    <ToastHost>
      <div className="shell">
        <aside className="side">
          <Logo />
          <nav>
            {SIDE.map(([to, label, Icon]) => (
              <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `side-link ${isActive ? 'on' : ''} ${to === '/new' ? 'accent' : ''}`}>
                <Icon size={20} stroke={1.8} /><span>{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="side-foot">
            <NavLink to="/settings" className={({ isActive }) => `side-link ${isActive ? 'on' : ''}`}><IconSettings size={20} stroke={1.8} /><span>Настройки</span></NavLink>
            <button className="side-link" onClick={logout}><IconLogout size={20} stroke={1.8} /><span>Выйти</span></button>
          </div>
        </aside>

        <header className="topbar">
          <Logo />
          <button className="icon-btn" onClick={() => nav('/settings')} aria-label="Настройки"><IconSettings size={22} /></button>
        </header>

        <main className="main">
          {auth.mock && (
            <div className="mock-banner">
              <span><b>Тестовый режим.</b> Вместо ИИ — заглушки, деньги не тратятся.</span>
              <button className="link-btn" onClick={async () => { await put('/settings', { mock: '0' }); check() }}>Выключить</button>
            </div>
          )}
          <Suspense fallback={<div className="page"><div className="skel" style={{ height: 240 }} /></div>}>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/new" element={<NewVideo />} />
              <Route path="/p/:id" element={<Project />} />
              <Route path="/autopilot" element={<Autopilot />} />
              <Route path="/channels" element={<Channels />} />
              <Route path="/brand" element={<Brand />} />
              <Route path="/cast" element={<Cast />} />
              <Route path="/calendar" element={<Calendar />} />
              <Route path="/stats" element={<Stats />} />
              <Route path="/settings" element={<Settings onLogout={logout} />} />
              <Route path="*" element={<Home />} />
            </Routes>
          </Suspense>
        </main>

        <nav className="tabbar">
          {NAV.map(([to, label, Icon]) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `tab ${isActive ? 'on' : ''} ${to === '/new' ? 'plus' : ''}`}>
              <span className="tab-ico"><Icon size={to === '/new' ? 26 : 23} stroke={to === '/new' ? 2.4 : 1.8} /></span>
              {to !== '/new' && <span className="tab-label">{label}</span>}
            </NavLink>
          ))}
        </nav>
      </div>
    </ToastHost>
  )
}
