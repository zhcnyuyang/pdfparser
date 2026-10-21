import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  base: './',
  build: {
    outDir: '../frontpage',
    emptyOutDir: true,
    rolldownOptions: {
      input: ['index.html', 'preconfig.html', 'settings.html'],
    },
  },
})
