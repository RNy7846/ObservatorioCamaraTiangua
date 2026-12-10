import { ArrowDownRight, ArrowUpRight } from 'lucide-react'
import type { Summary } from '@/lib/types'
import { brl, brlCompact, int, MESES_LONGOS, pct } from '@/lib/format'
import { Card, CardContent } from '@/components/ui'
import { StackBar } from '@/components/common'

export function HeroKpis({ summary, ano }: { summary: Summary; ano: number }) {
  const f = summary.financeiro.por_ano[String(ano)]
  const leis = summary.leis.por_ano[String(ano)]
  const c = summary.financeiro.contratos
  if (!f) return null
  const yoy = f.variacao_yoy
  const parcial = f.ultimo_mes_com_dado < 12

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Card>
        <CardContent>
          <p className="kicker">Total pago em {ano}</p>
          <p className="tabular mt-2 text-3xl font-bold">{brlCompact(f.total_pago)}</p>
          <p className="tabular text-sm text-ink-2">{brl(f.total_pago)}</p>
          {yoy && (
            <p className="mt-2 flex items-center gap-1 text-sm text-ink-2">
              {yoy.variacao_pct >= 0 ? <ArrowUpRight className="h-4 w-4" aria-hidden /> : <ArrowDownRight className="h-4 w-4" aria-hidden />}
              <span className="tabular font-semibold text-ink">
                {yoy.variacao_pct >= 0 ? '+' : ''}
                {pct(yoy.variacao_pct)}
              </span>
              vs. {ano - 1} ({yoy.periodo})
            </p>
          )}
          {parcial && <p className="mt-1 text-xs text-ink-3">Dados publicados até {MESES_LONGOS[f.ultimo_mes_com_dado - 1]}.</p>}
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <p className="kicker">Custo por habitante</p>
          <p className="tabular mt-2 text-3xl font-bold">{f.custo_per_capita == null ? '—' : brl(f.custo_per_capita)}</p>
          <p className="text-sm text-ink-2">
            por morador de Tianguá em {ano}
          </p>
          <p className="mt-2 text-xs text-ink-3">
            População IBGE {f.populacao_ano_referencia}: <span className="tabular">{int(f.populacao)}</span> hab.
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <p className="kicker">Contratos vigentes</p>
          <p className="tabular mt-2 text-3xl font-bold">{int(c.vigentes)}</p>
          <p className="tabular text-sm text-ink-2">{brl(c.valor_vigentes)} em valor atualizado</p>
          <p className="mt-2 text-xs text-ink-3">Vigência em curso na data da última sincronização.</p>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <p className="kicker">Leis aprovadas em {ano}</p>
          {leis ? (
            <>
              <p className="tabular mt-2 text-3xl font-bold">{int(leis.total)}</p>
              <div className="mt-2">
                <StackBar
                  label={`${leis.substantivas} substantivas, ${leis.simbolicas} simbólicas`}
                  parts={[
                    { value: leis.substantivas, color: 'var(--substantiva)', label: 'Substantivas' },
                    { value: leis.simbolicas, color: 'var(--simbolica)', label: 'Homenagens/denominações', hatch: true },
                  ]}
                />
              </div>
              <p className="mt-1.5 text-sm text-ink-2">
                <strong className="tabular text-ink">{pct(leis.pct_substantivas)}</strong> políticas públicas ·{' '}
                <span className="tabular">{pct(100 - leis.pct_substantivas)}</span> homenagens e denominações
              </p>
            </>
          ) : (
            <p className="mt-2 text-ink-2">Sem normas publicadas neste ano.</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
