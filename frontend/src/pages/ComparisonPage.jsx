import React from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { getComparison } from '../api/client'
import { CompetitorBarChart } from '../components/Charts'
import { Spinner, ErrorMessage } from '../components/Cards'

export default function ComparisonPage() {
  const { ticker } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['comparison', ticker],
    queryFn: () => getComparison(ticker),
  })

  if (isLoading) return <Spinner />
  if (error) return <ErrorMessage ticker={ticker} />

  // Prefer ranked (sorted by market cap) over raw comparison_table
  const rows = data?.ranked ?? data?.comparison_table ?? []

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-800">Competitor Comparison — {ticker}</h1>

      <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-sm">
        <CompetitorBarChart rows={rows} />
      </div>

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50">
              <tr>
                {['Rank','Ticker','Company','Market Cap','Revenue','Net Margin','PE','Rev Growth'].map(h => (
                  <th key={h} className="text-left px-4 py-3 text-gray-500 font-medium whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr
                  key={r.ticker}
                  className={`border-t border-gray-100 ${r.ticker === ticker ? 'bg-blue-50 font-semibold' : 'hover:bg-gray-50'}`}
                >
                  <td className="px-4 py-3">{r.rank ?? '—'}</td>
                  <td className="px-4 py-3 font-mono text-blue-700">{r.ticker}</td>
                  <td className="px-4 py-3">{r.name}</td>
                  <td className="px-4 py-3">{r.market_cap ? `$${(r.market_cap/1e9).toFixed(1)}B` : 'N/A'}</td>
                  <td className="px-4 py-3">{r.revenue   ? `$${(r.revenue/1e9).toFixed(1)}B`    : 'N/A'}</td>
                  <td className="px-4 py-3">{r.net_margin        != null ? `${r.net_margin.toFixed(1)}%`        : 'N/A'}</td>
                  <td className="px-4 py-3">{r.pe_ratio          != null ? r.pe_ratio.toFixed(1)                : 'N/A'}</td>
                  <td className="px-4 py-3">{r.revenue_growth_yoy != null ? `${r.revenue_growth_yoy.toFixed(1)}%` : 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="text-sm text-gray-600 space-y-1">
        {data?.best_value_pe && (
          <p>Best value by PE: <strong>{data.best_value_pe.ticker}</strong> (PE {data.best_value_pe.pe_ratio?.toFixed(1)})</p>
        )}
        {data?.highest_margin && (
          <p>Highest net margin: <strong>{data.highest_margin.ticker}</strong> ({data.highest_margin.net_margin?.toFixed(1)}%)</p>
        )}
        {data?.fastest_growth && (
          <p>Fastest revenue growth: <strong>{data.fastest_growth.ticker}</strong> ({data.fastest_growth.revenue_growth_yoy?.toFixed(1)}% YoY)</p>
        )}
      </div>
    </div>
  )
}
