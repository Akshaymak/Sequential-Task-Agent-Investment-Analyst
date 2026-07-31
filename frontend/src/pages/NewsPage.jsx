import React from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { getNews } from '../api/client'
import { SentimentBadge, Spinner, ErrorMessage } from '../components/Cards'
import { SentimentChart } from '../components/Charts'

export default function NewsPage() {
  const { ticker } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['news', ticker],
    queryFn: () => getNews(ticker),
  })

  if (isLoading) return <Spinner />
  if (error) return <ErrorMessage ticker={ticker} />

  const articles  = data?.news ?? []
  const agg       = data?.sentiment?.aggregate ?? {}
  const analyzed  = data?.sentiment?.articles ?? []

  const sentMap = {}
  analyzed.forEach(a => { sentMap[a.article_id] = a })

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-800">News & Sentiment — {ticker}</h1>

      {/* Aggregate */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm flex flex-col md:flex-row gap-6">
        <div className="min-w-max">
          <h2 className="text-sm font-semibold text-gray-500 mb-2">Overall Sentiment</h2>
          <SentimentBadge sentiment={agg.overall_sentiment} confidence={agg.average_confidence ?? 0} />
          <p className="text-xs text-gray-400 mt-2">
            {agg.total_articles ?? 0} articles &nbsp;·&nbsp; avg risk: {(agg.average_risk_score ?? 50).toFixed(0)}/100
          </p>
          {agg.key_events?.length > 0 && (
            <div className="mt-3">
              <div className="text-xs font-medium text-gray-500 mb-1">Key Events Detected</div>
              <div className="flex flex-wrap gap-1">
                {agg.key_events.map(e => (
                  <span key={e} className="bg-yellow-100 text-yellow-700 text-xs px-2 py-0.5 rounded-full">
                    {e.replace(/_/g, ' ')}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex-1">
          <SentimentChart sentimentData={agg} />
        </div>
      </div>

      {/* Articles */}
      <div className="space-y-3">
        {articles.length === 0 && (
          <p className="text-gray-500 text-sm">No news articles found for this ticker.</p>
        )}
        {articles.map(art => {
          const analysis = sentMap[art.id] ?? {}
          return (
            <div key={art.id} className="bg-white rounded-xl border border-gray-200 p-4 shadow-sm">
              <div className="flex items-start justify-between gap-3 flex-wrap">
                <a
                  href={art.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm font-medium text-blue-700 hover:underline leading-tight"
                >
                  {art.title}
                </a>
                {analysis.sentiment && (
                  <SentimentBadge sentiment={analysis.sentiment} confidence={analysis.confidence ?? 0} />
                )}
              </div>
              <div className="flex gap-3 mt-1 text-xs text-gray-400">
                <span>{art.source}</span>
                {art.published_at && <span>{new Date(art.published_at).toLocaleDateString()}</span>}
              </div>
              {analysis.key_events?.length > 0 && (
                <div className="flex gap-1 mt-2 flex-wrap">
                  {analysis.key_events.map(e => (
                    <span key={e} className="bg-orange-50 text-orange-600 text-xs px-2 py-0.5 rounded-full">
                      {e.replace(/_/g, ' ')}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
