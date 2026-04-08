import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import Dashboard from './pages/Dashboard.jsx'
import Setup from './pages/Setup.jsx'
import Search from './pages/Search.jsx'
import Review from './pages/Review.jsx'
import History from './pages/History.jsx'

const nav = [
  { to: '/',        label: '🏠 Dashboard' },
  { to: '/setup',   label: '📄 Setup' },
  { to: '/search',  label: '🔍 Search' },
  { to: '/review',  label: '✅ Review' },
  { to: '/history', label: '📊 History' },
]

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen">
        {/* Sidebar */}
        <aside className="w-56 bg-gray-900 border-r border-gray-800 flex flex-col p-4 gap-1 fixed h-full">
          <div className="mb-6 px-2">
            <h1 className="text-xl font-bold text-white">🤖 Job Bot</h1>
            <p className="text-xs text-gray-500 mt-1">AI-powered job search</p>
          </div>
          {nav.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-blue-600 text-white'
                    : 'text-gray-400 hover:bg-gray-800 hover:text-white'
                }`
              }
            >
              {label}
            </NavLink>
          ))}
        </aside>

        {/* Main content */}
        <main className="ml-56 flex-1 p-8 max-w-6xl">
          <Routes>
            <Route path="/"        element={<Dashboard />} />
            <Route path="/setup"   element={<Setup />} />
            <Route path="/search"  element={<Search />} />
            <Route path="/review"  element={<Review />} />
            <Route path="/history" element={<History />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
