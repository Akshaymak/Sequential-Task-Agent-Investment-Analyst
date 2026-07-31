import React from 'react'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Layout from './components/Layout'
import HomePage from './pages/HomePage'
import DashboardPage from './pages/DashboardPage'
import ComparisonPage from './pages/ComparisonPage'
import NewsPage from './pages/NewsPage'
import ReportsPage from './pages/ReportsPage'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 5 * 60 * 1000, retry: 1 } },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="dashboard/:ticker" element={<DashboardPage />} />
            <Route path="comparison/:ticker" element={<ComparisonPage />} />
            <Route path="news/:ticker" element={<NewsPage />} />
            <Route path="reports/:ticker" element={<ReportsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
