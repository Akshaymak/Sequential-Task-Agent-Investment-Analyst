import React, { useEffect, useRef } from 'react'

// ---------------------------------------------------------------------------
// Thin wrapper around the global Plotly object (loaded via <script> in index.html)
// Avoids all bundler / Node-polyfill issues with plotly.js source imports.
// ---------------------------------------------------------------------------

function PlotlyChart({ data, layout, style }) {
  const ref = useRef(null)

  useEffect(() => {
    if (!ref.current || !window.Plotly) return
    window.Plotly.newPlot(ref.current, data, {
      template: 'plotly_white',
      margin: { t: 40, r: 20, b: 40, l: 60 },
      ...layout,
    }, { displayModeBar: false, responsive: true })

    return () => {
      if (ref.current && window.Plotly) window.Plotly.purge(ref.current)
    }
  }, [data, layout])

  return <div ref={ref} style={{ width: '100%', ...style }} />
}

// ---------------------------------------------------------------------------
// Candlestick chart
// ---------------------------------------------------------------------------
export function CandlestickChart({ history, currency }) {
  if (!history || history.length === 0)
    return <p className="text-gray-400 text-sm">No price data available.</p>

  const dates  = history.map(r => r.Date || r.Datetime)
  const opens  = history.map(r => r.Open)
  const highs  = history.map(r => r.High)
  const lows   = history.map(r => r.Low)
  const closes = history.map(r => r.Close)

  // Detect currency label: INR for Indian exchanges, else USD
  const currencyLabel = currency || 'USD'

  return (
    <PlotlyChart
      data={[{ type: 'candlestick', x: dates, open: opens, high: highs, low: lows, close: closes, name: 'OHLC' }]}
      layout={{
        title: '1-Year Price History',
        xaxis: { title: 'Date', rangeslider: { visible: false } },
        yaxis: { title: `Price (${currencyLabel})` },
        height: 380,
      }}
    />
  )
}

// ---------------------------------------------------------------------------
// Competitor bar + line chart
// ---------------------------------------------------------------------------
export function CompetitorBarChart({ rows }) {
  if (!rows || rows.length === 0)
    return <p className="text-gray-400 text-sm">No competitor data available.</p>

  const tickers  = rows.map(r => r.ticker)
  const revenues = rows.map(r => r.revenue || 0)
  const margins  = rows.map(r => r.net_margin || 0)

  return (
    <PlotlyChart
      data={[
        { type: 'bar',     x: tickers, y: revenues, name: 'Revenue',       marker: { color: '#3b82f6' } },
        { type: 'scatter', x: tickers, y: margins,  name: 'Net Margin %',  yaxis: 'y2',
          mode: 'lines+markers', marker: { color: '#f97316' } },
      ]}
      layout={{
        title: 'Revenue & Net Margin vs Peers',
        yaxis:  { title: 'Revenue' },
        yaxis2: { title: 'Net Margin (%)', overlaying: 'y', side: 'right' },
        legend: { orientation: 'h', y: -0.25 },
        height: 320,
        margin: { t: 40, r: 60, b: 60, l: 60 },
      }}
    />
  )
}

// ---------------------------------------------------------------------------
// Radar / spider chart
// ---------------------------------------------------------------------------
export function RadarChart({ ratios }) {
  if (!ratios) return null

  const fields = ['gross_margin', 'operating_margin', 'net_margin', 'roe', 'roa']
  const labels = fields.map(f => f.replace(/_/g, ' ').toUpperCase())
  const rawValues = fields.map(f => ratios[f])

  // If all values are null/undefined/0 there's nothing meaningful to show
  const hasData = rawValues.some(v => v !== null && v !== undefined && v !== 0)
  if (!hasData)
    return <p className="text-gray-400 text-sm text-center py-8">Financial ratio data not available.</p>

  const values = rawValues.map(v => Math.min(100, Math.max(0, v || 0)))

  return (
    <PlotlyChart
      data={[{
        type: 'scatterpolar',
        r: [...values, values[0]],
        theta: [...labels, labels[0]],
        fill: 'toself',
        name: 'Financial Health',
        marker: { color: '#3b82f6' },
      }]}
      layout={{
        title: 'Financial Health Radar',
        polar: { radialaxis: { visible: true, range: [0, 100] } },
        showlegend: false,
        height: 320,
        margin: { t: 40, r: 20, b: 20, l: 20 },
      }}
    />
  )
}

// ---------------------------------------------------------------------------
// Sentiment distribution bar chart
// ---------------------------------------------------------------------------
export function SentimentChart({ sentimentData }) {
  if (!sentimentData) return null

  const pos = sentimentData.positive_count ?? 0
  const neu = sentimentData.neutral_count  ?? 0
  const neg = sentimentData.negative_count ?? 0

  // No articles analysed yet — skip rendering the empty chart
  if (pos === 0 && neu === 0 && neg === 0)
    return <p className="text-gray-400 text-sm mt-2">No sentiment data available.</p>

  return (
    <PlotlyChart
      data={[{
        type: 'bar',
        x: ['Positive', 'Neutral', 'Negative'],
        y: [pos, neu, neg],
        marker: { color: ['#22c55e', '#94a3b8', '#ef4444'] },
        name: 'Articles',
      }]}
      layout={{
        title: 'News Sentiment Distribution',
        showlegend: false,
        height: 260,
        margin: { t: 40, r: 10, b: 40, l: 40 },
      }}
    />
  )
}
