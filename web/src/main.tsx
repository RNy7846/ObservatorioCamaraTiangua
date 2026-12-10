import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router-dom'
import './index.css'
import App from './App'
import { AppStateProvider } from '@/lib/app-state'
import { registrarServiceWorker } from '@/lib/install'

registrarServiceWorker()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* HashRouter: recarregar páginas internas no GitHub Pages nunca dá 404 */}
    <HashRouter>
      <AppStateProvider>
        <App />
      </AppStateProvider>
    </HashRouter>
  </StrictMode>,
)
