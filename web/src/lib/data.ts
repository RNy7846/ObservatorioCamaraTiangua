import { useEffect, useState } from 'react'

// Sempre relativo ao BASE_URL do Vite (funciona em / e em /<repo>/ no GitHub Pages)
export const dataUrl = (file: string) => `${import.meta.env.BASE_URL}data/${file}`

const cache = new Map<string, Promise<unknown>>()

export function loadJson<T>(file: string): Promise<T> {
  if (!cache.has(file)) {
    cache.set(
      file,
      fetch(dataUrl(file), { cache: 'no-cache' }).then((r) => {
        if (!r.ok) throw new Error(`${file}: HTTP ${r.status}`)
        return r.json()
      }),
    )
  }
  return cache.get(file) as Promise<T>
}

export type Loadable<T> = { data: T | null; error: string | null; loading: boolean }

export function useJson<T>(file: string): Loadable<T> {
  const [state, setState] = useState<Loadable<T>>({ data: null, error: null, loading: true })
  useEffect(() => {
    let alive = true
    loadJson<T>(file)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((e: Error) => {
        cache.delete(file)
        if (alive) setState({ data: null, error: e.message, loading: false })
      })
    return () => {
      alive = false
    }
  }, [file])
  return state
}
