import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api = axios.create({ baseURL: BASE_URL, timeout: 120_000 })

export const analyze          = (ticker) => api.post('/analyze', { ticker }).then(r => r.data)
export const getDashboard     = (ticker) => api.get(`/dashboard/${ticker}`).then(r => r.data)
export const getHistory       = (ticker) => api.get(`/history/${ticker}`).then(r => r.data)
export const getNews          = (ticker) => api.get(`/news/${ticker}`).then(r => r.data)
export const getRatios        = (ticker) => api.get(`/ratios/${ticker}`).then(r => r.data)
export const getComparison    = (ticker) => api.get(`/comparison/${ticker}`).then(r => r.data)
export const getRecommendation= (ticker) => api.get(`/recommendation/${ticker}`).then(r => r.data)
