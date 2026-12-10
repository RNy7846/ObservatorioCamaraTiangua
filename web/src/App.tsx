import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import { StatusBar } from '@/components/StatusBar'
import { SupplierDrawer } from '@/components/SupplierDrawer'
import { CouncilorDrawer } from '@/components/CouncilorDrawer'
import { InstallBanner } from '@/components/InstallPrompt'
import { PainelPage } from '@/pages/Painel'
import { VereadoresPage } from '@/pages/Vereadores'
import { PlenarioPage } from '@/pages/Plenario'
import { ExplorarPage } from '@/pages/Explorar'
import { CearaPage } from '@/pages/Ceara'
import { CamaraCearaPage } from '@/pages/CamaraCeara'
import { cn } from '@/lib/format'

const NAV = [
  { to: '/', label: 'Painel' },
  { to: '/vereadores', label: 'Raio-X dos Vereadores' },
  { to: '/plenario', label: 'Plenário (Sessões e Votos)' },
  { to: '/explorar', label: 'Explorador de Dados' },
  { to: '/ceara', label: 'Ceará: 184 Câmaras' },
]

export default function App() {
  const { pathname, search } = useLocation()
  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])

  return (
    <div className="min-h-screen">
      <StatusBar />
      <header className="border-b border-rule bg-surface">
        <div className="mx-auto max-w-7xl px-4 pt-6 sm:px-6">
          <p className="kicker">Dados abertos · Tianguá (CE)</p>
          <h1 className="section-title mt-1 text-3xl leading-tight sm:text-4xl">Observatório Legislativo de Tianguá</h1>
          <p className="mt-2 max-w-3xl text-ink-2">
            Quanto a Câmara Municipal gasta, o que aprova e como cada vereador atua — com dados oficiais coletados
            automaticamente todos os dias e links para cada documento de origem.
          </p>
          <nav aria-label="Seções" className="-mb-px mt-5 flex gap-1 overflow-x-auto">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={{ pathname: n.to, search: keepAno(search) }}
                end={n.to === '/'}
                className={({ isActive }) =>
                  cn(
                    'whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-semibold transition-colors',
                    isActive ? 'border-accent text-ink' : 'border-transparent text-ink-2 hover:text-ink',
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <Routes>
          <Route path="/" element={<PainelPage />} />
          <Route path="/vereadores" element={<VereadoresPage />} />
          <Route path="/plenario" element={<PlenarioPage />} />
          <Route path="/explorar" element={<ExplorarPage />} />
          <Route path="/ceara" element={<CearaPage />} />
          <Route path="/ceara/:slug" element={<CamaraCearaPage />} />
          <Route path="*" element={<PainelPage />} />
        </Routes>
      </main>
      <footer className="border-t border-rule bg-surface">
        <div className="mx-auto max-w-7xl px-4 py-6 text-sm text-ink-2 sm:px-6">
          Projeto cívico independente, sem vínculo com a Câmara Municipal de Tianguá. Fontes: Portal da Transparência da
          Câmara (camaratiangua.ce.gov.br), API de Dados Abertos do TCE-CE e IBGE. Os dados são reproduzidos como
          publicados; erros na origem aparecem aqui também. Código e metodologia abertos.
        </div>
      </footer>
      <SupplierDrawer />
      <CouncilorDrawer />
      <InstallBanner />
    </div>
  )
}

function keepAno(search: string) {
  const p = new URLSearchParams(search)
  const ano = p.get('ano')
  return ano ? `?ano=${ano}` : ''
}
