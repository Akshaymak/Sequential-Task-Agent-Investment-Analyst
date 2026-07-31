import React from 'react'

export default function HomePage() {
  const steps = [
    { icon: '🏦', label: 'Data Collection',     sub: 'yfinance · Finnhub · SEC EDGAR' },
    { icon: '✅', label: 'Data Validation',      sub: 'Quality checks & currency normalisation' },
    { icon: '📊', label: 'Financial Ratios',     sub: '20+ KPIs · liquidity · valuation' },
    { icon: '🏆', label: 'Competitor Analysis',  sub: 'Automatic peer group benchmarking' },
    { icon: '📰', label: 'News & Sentiment',     sub: 'IBM Granite NLP · NewsAPI · Marketaux' },
    { icon: '⚠️', label: 'Risk Assessment',      sub: '8-dimension weighted risk score' },
    { icon: '🔮', label: 'Price Prediction',     sub: 'Technical analysis + Granite AI' },
    { icon: '💡', label: 'Recommendation',       sub: 'Strong Buy to Strong Sell + explained' },
    { icon: '📄', label: 'Report Export',        sub: 'HTML · PDF · JSON with Plotly charts' },
  ]

  return (
    <div className="max-w-3xl mx-auto mt-16 text-center">
      <h1 className="text-4xl font-bold text-gray-800 mb-4">
        Investment Analyst Agent
      </h1>
      <p className="text-lg text-gray-500 mb-8">
        AI-powered sequential analysis using IBM Granite, Langflow &amp; Orchestrate.
        <br />
        Enter a ticker in the search bar above to start a full 10-step analysis.
      </p>

      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-left mt-8">
        {steps.map(item => (
          <div key={item.label} className="bg-white rounded-xl border border-gray-200 p-4 shadow-sm">
            <div className="text-2xl mb-1">{item.icon}</div>
            <div className="font-semibold text-gray-800 text-sm">{item.label}</div>
            <div className="text-xs text-gray-500 mt-1">{item.sub}</div>
          </div>
        ))}
      </div>

      <p className="text-xs text-gray-400 mt-12">
        Powered by IBM watsonx.ai · Granite 13B · Langflow · Orchestrate
      </p>
    </div>
  )
}
