import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'

type Theme = 'light' | 'dark'

interface AppState {
  theme: Theme
  toggleTheme: () => void
  ano: number | null
  setAno: (a: number) => void
}

const Ctx = createContext<AppState | null>(null)

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(
    () => (document.documentElement.dataset.theme as Theme) || 'light',
  )
  const [params, setParams] = useSearchParams()
  const ano = params.get('ano') ? Number(params.get('ano')) : null

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  const toggleTheme = useCallback(() => {
    setTheme((t) => {
      const n = t === 'dark' ? 'light' : 'dark'
      try {
        localStorage.setItem('obs-theme', n)
      } catch {
        /* armazenamento indisponível */
      }
      return n
    })
  }, [])

  const setAno = useCallback(
    (a: number) => {
      setParams(
        (p) => {
          const n = new URLSearchParams(p)
          n.set('ano', String(a))
          return n
        },
        { replace: true },
      )
    },
    [setParams],
  )

  const value = useMemo(() => ({ theme, toggleTheme, ano, setAno }), [theme, toggleTheme, ano, setAno])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAppState() {
  const v = useContext(Ctx)
  if (!v) throw new Error('AppStateProvider ausente')
  return v
}

/** Lê tokens CSS atuais (as cores mudam com o tema). */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** Abre/fecha drawers via query string (?vereador=ID, ?fornecedor=NOME) — compatível com HashRouter. */
export function useDrawerParam(key: string) {
  const [params, setParams] = useSearchParams()
  const value = params.get(key)
  const open = useCallback(
    (v: string) =>
      setParams((p) => {
        const n = new URLSearchParams(p)
        n.set(key, v)
        return n
      }),
    [key, setParams],
  )
  const close = useCallback(
    () =>
      setParams((p) => {
        const n = new URLSearchParams(p)
        n.delete(key)
        return n
      }),
    [key, setParams],
  )
  return { value, open, close }
}
