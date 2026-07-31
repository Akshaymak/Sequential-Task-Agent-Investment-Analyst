import React from 'react'

const REC_COLORS = {
  'Strong Buy':  'bg-green-100 text-green-800',
  'Buy':         'bg-emerald-100 text-emerald-800',
  'Accumulate':  'bg-teal-100 text-teal-800',
  'Hold':        'bg-yellow-100 text-yellow-800',
  'Reduce':      'bg-orange-100 text-orange-800',
  'Sell':        'bg-red-100 text-red-800',
  'Strong Sell': 'bg-red-200 text-red-900',
}

export function RecommendationCard({ data }) {
  if (!data) return null
  const color = REC_COLORS[data.recommendation] || 'bg-gray-100 text-gray-800'
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
      <h2 className="text-sm font-semibold text-gray-500 mb-2">AI Recommendation</h2>
      <span className={`inline-block px-4 py-2 rounded-full text-lg font-bold mb-3 ${color}`}>
        {data.recommendation}
      </span>
      <div className="flex gap-4 text-sm text-gray-600 mb-3 flex-wrap">
        <span>Confidence: <strong>{Math.round((data.confidence || 0) * 100)}%</strong></span>
        <span>Risk: <strong className="capitalize">{data.risk_level}</strong></span>
        <span>Horizon: <strong className="capitalize">{data.investment_horizon}</strong></span>
      </div>
      <p className="text-sm text-gray-700 leading-relaxed">{data.reasoning}</p>
    </div>
  )
}

export function RiskMeter({ score, level }) {
  const color = score < 25 ? '#22c55e' : score < 50 ? '#eab308' : score < 75 ? '#f97316' : '#ef4444'
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
      <h2 className="text-sm font-semibold text-gray-500 mb-3">Risk Assessment</h2>
      <div className="flex items-center gap-4">
        <div
          className="w-20 h-20 rounded-full flex items-center justify-center text-xl font-bold text-white flex-shrink-0"
          style={{ background: color }}
        >
          {Math.round(score || 0)}
        </div>
        <div>
          <div className="text-lg font-semibold capitalize">{level || 'N/A'}</div>
          <div className="text-xs text-gray-500">Overall Risk Score / 100</div>
        </div>
      </div>
    </div>
  )
}

export function SentimentBadge({ sentiment, confidence }) {
  const color =
    sentiment === 'positive' ? 'bg-green-100 text-green-700' :
    sentiment === 'negative' ? 'bg-red-100 text-red-700' :
    'bg-gray-100 text-gray-600'
  return (
    <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium capitalize ${color}`}>
      {sentiment || 'neutral'} ({Math.round((confidence || 0) * 100)}%)
    </span>
  )
}

export function KpiGrid({ kpis }) {
  if (!kpis) return null
  const entries = Object.entries(kpis).filter(([, v]) => v !== null && v !== undefined)
  if (entries.length === 0)
    return <p className="text-gray-400 text-sm">KPI data not available for this ticker.</p>
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
      {entries.map(([k, v]) => (
        <div key={k} className="bg-white rounded-lg border border-gray-200 px-4 py-3 shadow-sm">
          <div className="text-xs text-gray-400 capitalize">{k.replace(/_/g, ' ')}</div>
          <div className="text-sm font-semibold text-gray-800 truncate">
            {typeof v === 'number'
              ? v.toLocaleString(undefined, { maximumFractionDigits: 4 })
              : String(v)}
          </div>
        </div>
      ))}
    </div>
  )
}

export function Spinner() {
  return (
    <div className="flex items-center justify-center h-40">
      <div className="w-10 h-10 border-4 border-blue-400 border-t-transparent rounded-full animate-spin" />
    </div>
  )
}

export function ErrorMessage({ ticker }) {
  return (
    <div className="text-center mt-16">
      <p className="text-red-500 font-medium">No data found for <strong>{ticker}</strong>.</p>
      <p className="text-sm text-gray-500 mt-2">
        Run an analysis first — type the ticker in the search bar above and click <strong>Analyze</strong>.
      </p>
    </div>
  )
}
