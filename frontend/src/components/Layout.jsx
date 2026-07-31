import React, { useState } from 'react'
import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { analyze } from '../api/client'

function SearchBar() {
  const [ticker, setTicker] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const handleAnalyze = async (e) => {
    e.preventDefault()
    const t = ticker.trim().toUpperCase()
    if (!t) return
    setLoading(true)
    setError('')
    try {
      await analyze(t)
      navigate(`/dashboard/${t}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Analysis failed. Check the ticker and try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={handleAnalyze} className="flex gap-2 items-center">
      <input
        type="text"
        value={ticker}
        onChange={e => setTicker(e.target.value.toUpperCase())}
        placeholder="Enter ticker (e.g. AAPL)"
        className="border border-gray-300 rounded-lg px-4 py-2 text-sm w-48 focus:outline-none focus:ring-2 focus:ring-blue-400"
        disabled={loading}
      />
      <button
        type="submit"
        disabled={loading || !ticker.trim()}
        className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
      >
        {loading ? 'Analyzing...' : 'Analyze'}
      </button>
      {error && <span className="text-red-500 text-xs ml-2">{error}</span>}
    </form>
  )
}

export default function Layout() {
  return (
    <div className="min-h-screen flex flex-col bg-gray-50">
      <nav className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-6">
          <span className="font-bold text-blue-700 text-lg tracking-tight">
            Investment Analyst AI
          </span>
          <NavLink
            to="/"
            className={({ isActive }) =>
              `text-sm font-medium ${isActive ? 'text-blue-600' : 'text-gray-600 hover:text-gray-900'}`
            }
          >
            Home
          </NavLink>
        </div>
        <SearchBar />
      </nav>

      <main className="flex-1 p-6 max-w-7xl mx-auto w-full">
        <Outlet />
      </main>

      <footer className="text-center text-xs text-gray-400 py-4 border-t border-gray-100">
        Investment Analyst Agent — IBM Granite + Langflow + Orchestrate
      </footer>
    </div>
  )
}
