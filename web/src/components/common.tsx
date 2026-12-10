import type { ReactNode } from 'react'
import { Skeleton } from '@/components/ui'
import { cn } from '@/lib/format'

export function SectionHeader({ n, kicker, title, children }: { n?: number; kicker?: string; title: string; children?: ReactNode }) {
  return (
    <div className="mb-5 border-t-2 border-ink pt-3">
      <p className="kicker">{n ? `Seção ${n}` : ''}{n && kicker ? ' · ' : ''}{kicker}</p>
      <h2 className="section-title mt-1 text-2xl sm:text-3xl">{title}</h2>
      {children && <div className="mt-2 max-w-3xl text-ink-2">{children}</div>}
    </div>
  )
}

export function LoadState({ loading, error, children, h = 'h-64' }: { loading: boolean; error: string | null; children: ReactNode; h?: string }) {
  if (error)
    return (
      <div className="rounded-lg border border-rule bg-surface p-5 text-sm text-ink-2">
        Não foi possível carregar os dados ({error}). Tente recarregar a página.
      </div>
    )
  if (loading) return <Skeleton className={cn('w-full', h)} />
  return <>{children}</>
}

export function Legend({ items }: { items: { label: string; color: string; hatch?: boolean; glyph?: string }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className={cn('swatch inline-flex h-3.5 w-3.5 items-center justify-center rounded-sm text-[9px] font-bold text-white', i.hatch && 'hatch')}
            style={{ background: i.color }}
          >
            {i.glyph}
          </span>
          {i.label}
        </li>
      ))}
    </ul>
  )
}

/** Barra empilhada fina em HTML (substantiva × simbólica, placar de votos). */
export function StackBar({
  parts,
  height = 8,
  label,
}: {
  parts: { value: number; color: string; label: string; hatch?: boolean }[]
  height?: number
  label: string
}) {
  const total = parts.reduce((a, p) => a + p.value, 0)
  if (!total) return <div className="rounded-full bg-surface-2" style={{ height }} aria-label={`${label}: sem dados`} />
  return (
    <div className="flex w-full gap-[2px] overflow-hidden rounded-full" style={{ height }} role="img" aria-label={label}>
      {parts
        .filter((p) => p.value > 0)
        .map((p) => (
          <div
            key={p.label}
            title={`${p.label}: ${p.value}`}
            className={cn('swatch h-full', p.hatch && 'hatch')}
            style={{ width: `${(p.value / total) * 100}%`, background: p.color }}
          />
        ))}
    </div>
  )
}

export function Stat({ label, value, sub, className }: { label: string; value: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <div className={className}>
      <p className="text-xs text-ink-3">{label}</p>
      <p className="tabular text-xl font-semibold">{value}</p>
      {sub && <p className="text-xs text-ink-2">{sub}</p>}
    </div>
  )
}
