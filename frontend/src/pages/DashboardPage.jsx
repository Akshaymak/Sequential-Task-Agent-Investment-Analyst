import React, { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { getDashboard, getHistory } from '../api/client'
import { RecommendationCard, RiskMeter, SentimentBadge, KpiGrid, Spinner, ErrorMessage } from '../components/Cards'
import { CandlestickChart, RadarChart, SentimentChart } from '../components/Charts'

export default function DashboardPage() {
  const { ticker } = useParams()

  const { data: dash, isLoading, error } = useQuery({
    queryKey: ['dashboard', ticker],
    queryFn: () => getDashboard(ticker),
  })

  const { data: histData, isLoading: histLoading } = useQuery({
    queryKey: ['history', ticker],
    queryFn: () => getHistory(ticker),
  })

  if (isLoading) return <Spinner />
  if (error) return <ErrorMessage ticker={ticker} />

  const {
    company_name, sector, industry, current_price, market_cap,
    currency,
    kpis, ratios, risk_assessment, sentiment_analysis, recommendation, predictions,
  } = dash

  return (
    <div className="space-y-6">

      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-800">{company_name} ({ticker})</h1>
          <p className="text-sm text-gray-500">{sector} · {industry}</p>
        </div>
        <div className="text-right">
          <div className="text-2xl font-bold text-blue-700">
            {current_price != null
              ? `${currency === 'INR' ? '₹' : '$'}${current_price.toLocaleString()}`
              : 'N/A'}
          </div>
          <div className="text-xs text-gray-400">
            Mkt Cap: {market_cap
              ? `${currency === 'INR' ? '₹' : '$'}${(market_cap / 1e9).toFixed(1)}B`
              : 'N/A'}
          </div>
        </div>
      </div>

      {/* Recommendation + Risk */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <RecommendationCard data={recommendation} />
        <RiskMeter
          score={risk_assessment?.overall_risk_score ?? 50}
          level={risk_assessment?.risk_level ?? 'medium'}
        />
      </div>

      {/* Candlestick */}
      <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-sm">
        <h2 className="text-sm font-semibold text-gray-500 mb-2">Price History</h2>
        {histLoading ? <Spinner /> : <CandlestickChart history={histData?.history ?? []} currency={currency} />}
      </div>

      {/* Predictions */}
      {predictions && (
        <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-500 mb-4">Price Predictions</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {['short_term', 'medium_term', 'long_term'].map(h => {
              const pred = predictions[h]
              if (!pred) return null
              const color =
                pred.outlook === 'bullish' ? 'text-green-600' :
                pred.outlook === 'bearish' ? 'text-red-600' : 'text-yellow-600'
              return (
                <div key={h} className="text-center border border-gray-100 rounded-lg p-4">
                  <div className="text-xs text-gray-400 capitalize mb-1">{h.replace('_', ' ')}</div>
                  <div className={`text-lg font-bold capitalize ${color}`}>{pred.outlook}</div>
                  <div className="text-xs text-gray-500 mt-1">{pred.horizon}</div>
                  {pred.price_target?.mid && (
                    <div className="text-sm font-medium mt-1">${pred.price_target.mid}</div>
                  )}
                  <div className="text-xs text-gray-400">
                    {Math.round((pred.confidence ?? 0) * 100)}% confidence
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Sentiment + Radar */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-500 mb-3">Market Sentiment</h2>
          <SentimentBadge
            sentiment={sentiment_analysis?.overall_sentiment ?? 'neutral'}
            confidence={sentiment_analysis?.average_confidence ?? 0}
          />
          <div className="mt-4">
            <SentimentChart sentimentData={sentiment_analysis} />
          </div>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-sm">
          <RadarChart ratios={ratios} />
        </div>
      </div>

      {/* KPIs */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
        <h2 className="text-sm font-semibold text-gray-500 mb-4">Key Performance Indicators</h2>
        <KpiGrid kpis={kpis} />
      </div>

      {/* Nav links */}
      <div className="flex gap-3 flex-wrap text-sm">
        {[
          { to: `/comparison/${ticker}`, label: 'Competitor Comparison' },
          { to: `/news/${ticker}`,       label: 'News & Sentiment' },
          { to: `/reports/${ticker}`,    label: 'Full Report' },
        ].map(l => (
          <Link
            key={l.to} to={l.to}
            className="bg-blue-50 text-blue-700 border border-blue-200 px-4 py-2 rounded-lg hover:bg-blue-100 font-medium"
          >
            {l.label}
          </Link>
        ))}
      </div>

    </div>
  )
}
