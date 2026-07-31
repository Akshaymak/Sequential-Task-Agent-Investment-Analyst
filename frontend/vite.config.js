import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
  build: {
    outDir: 'build',
    // Plotly is loaded via script tag from public/ — exclude from bundle
    rollupOptions: {
      external: ['plotly.js-dist'],
      output: {
        globals: { 'plotly.js-dist': 'Plotly' },
      },
    },
  },
  optimizeDeps: {
    exclude: ['plotly.js', 'plotly.js-dist', 'react-plotly.js'],
  },
})
