import { useCallback, useMemo, useState } from 'react'
import type { AnoFinanceiro, Expense } from '@/lib/types'
import { brl, brlCompact, dateBR, MESES, pct } from '@/lib/format'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { EChart, baseOption, type Tokens } from '@/components/charts/EChart'
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, ExternalLink } from '@/components/ui'
import { Legend, LoadState, SectionHeader } from '@/components/common'

export const CATEGORIAS = [
  'Pessoal/Folha',
  'Consultoria e Serviços',
  'Manutenção e Obras',
  'Diárias e Viagens',
  'Tecnologia e Comunicação',
  'Materiais/Insumos',
  'Outros',
]

function DataTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-ink-2 hover:text-ink">Ver dados em tabela</summary>
      <div className="mt-2 max-h-72 overflow-auto">
        <table className="tabular w-full text-xs">
          <thead className="sticky top-0 bg-surface text-left text-ink-3">
            <tr>{head.map((h, i) => <th key={h} className={i ? 'py-1 text-right' : 'py-1'}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-rule">
                {r.map((c, j) => <td key={j} className={j ? 'py-1 text-right' : 'py-1'}>{c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

export function MoneySection({ f, ano }: { f: AnoFinanceiro; ano: number }) {
  const [categoria, setCategoria] = useState<string | null>(null)
  const fornecedor = useDrawerParam('fornecedor')

  const cats = useMemo(() => f.por_categoria.filter((c) => c.valor > 0), [f])

  const buildTreemap = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      tooltip: {
        ...baseOption(t).tooltip,
        formatter: (p: { name: string; value: number; data: { pct: number } }) =>
          `<b>${p.name}</b><br/>${brl(p.value)}<br/>R$ ${p.data.pct.toFixed(1).replace('.', ',')} de cada R$ 100`,
      },
      series: [
        {
          type: 'treemap',
          roam: false,
          nodeClick: false,
          breadcrumb: { show: false },
          width: '100%',
          height: '100%',
          top: 0,
          left: 0,
          itemStyle: { borderColor: t.surface, borderWidth: 2, gapWidth: 2, borderRadius: 4 },
          label: {
            show: true,
            color: '#fff',
            fontSize: 13,
            fontWeight: 600,
            overflow: 'truncate',
            ellipsis: '…',
            formatter: (p: { name: string; data: { pct: number } }) =>
              `${p.name}\n{v|R$ ${p.data.pct.toFixed(1).replace('.', ',')} de cada 100}`,
            rich: { v: { fontSize: 12, fontWeight: 400, color: '#fff', padding: [4, 0, 0, 0] } },
          },
          data: cats.map((c) => {
            const idx = CATEGORIAS.indexOf(c.categoria)
            const dim = categoria && categoria !== c.categoria
            return {
              name: c.categoria,
              value: c.valor,
              pct: c.pct,
              itemStyle: { color: t.series[idx >= 0 ? idx : 7], opacity: dim ? 0.35 : 1 },
              // células pequenas: só o nome (truncado) ou nada — tooltip e tabela trazem o valor
              label: c.pct >= 10
                ? { color: idx === 3 ? '#0b0b0b' : '#fff' }
                : { color: idx === 3 ? '#0b0b0b' : '#fff', show: c.pct >= 2.5, fontSize: 11, formatter: '{b}' },
            }
          }),
        },
      ],
    }),
    [cats, categoria],
  )

  const serie = f.serie_mensal
  const buildMensal = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      tooltip: {
        ...baseOption(t).tooltip,
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: t.axis } },
        valueFormatter: (v: number) => brl(v),
      },
      legend: { show: false },
      xAxis: {
        type: 'category',
        data: serie.map((s) => MESES[s.mes - 1]),
        axisLine: { lineStyle: { color: t.axis } },
        axisTick: { show: false },
        axisLabel: { color: t.ink3 },
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: t.grid } },
        axisLabel: { color: t.ink3, formatter: (v: number) => brlCompact(v).replace('R$ ', '') },
      },
      series: [
        {
          name: 'Pago',
          type: 'bar',
          barMaxWidth: 28,
          data: serie.map((s) => ({
            value: s.pago,
            itemStyle: s.atipico
              ? { color: t.serious, borderRadius: [4, 4, 0, 0], decal: { symbol: 'rect', dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: Math.PI / 4, color: 'rgba(0,0,0,.25)' } }
              : { color: t.series[0], borderRadius: [4, 4, 0, 0] },
          })),
          markPoint: {
            symbol: 'pin',
            symbolSize: 0,
            label: { show: true, color: t.ink, fontSize: 11, fontWeight: 600, formatter: '▲ atípico', offset: [0, -8] },
            data: serie
              .map((s, i) => (s.atipico ? { coord: [i, s.pago], value: s.pago } : null))
              .filter(Boolean),
          },
        },
        {
          name: 'Empenhado',
          type: 'line',
          data: serie.map((s) => s.empenhado),
          lineStyle: { width: 2, color: t.series[1] },
          itemStyle: { color: t.series[1], borderColor: t.surface, borderWidth: 2 },
          symbolSize: 8,
        },
        {
          name: 'Média móvel 3 meses (pago)',
          type: 'line',
          data: serie.map((s) => s.media_movel_3m),
          lineStyle: { width: 2, type: 'dashed', color: t.ink3 },
          itemStyle: { color: t.ink3 },
          symbol: 'none',
        },
      ],
    }),
    [serie],
  )

  const top10 = f.top_fornecedores.slice(0, 10)
  const buildTop = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      grid: { left: 4, right: 132, top: 18, bottom: 4, containLabel: false },
      tooltip: {
        ...baseOption(t).tooltip,
        formatter: (p: { name: string; value: number; dataIndex: number }) =>
          `<b>${p.name}</b><br/>${brl(p.value)} · ${pct(top10[p.dataIndex].pct)} do total pago<br/>${pct(top10[p.dataIndex].pct_acumulado)} acumulado no ranking<br/><i>clique para ver pagamentos e contratos</i>`,
      },
      xAxis: { type: 'value', show: false },
      yAxis: {
        type: 'category',
        inverse: true,
        data: top10.map((x) => x.fornecedor),
        axisLine: { show: false },
        axisTick: { show: false },
        // nome acima de cada barra: a barra usa toda a largura do card
        axisLabel: { inside: true, align: 'left', verticalAlign: 'bottom', padding: [0, 0, 9, 0], color: t.ink2, width: 300, overflow: 'truncate', ellipsis: '…', fontSize: 12 },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 12,
          cursor: 'pointer',
          data: top10.map((x) => x.valor),
          itemStyle: { color: t.series[0], borderRadius: [0, 4, 4, 0] },
          label: {
            show: true,
            position: 'right',
            color: t.ink2,
            fontSize: 11,
            formatter: (p: { value: number; dataIndex: number }) =>
              `${brlCompact(p.value)} · ${pct(top10[p.dataIndex].pct_acumulado)} acum.`,
          },
        },
      ],
    }),
    [top10],
  )

  return (
    <section aria-labelledby="dinheiro" className="mt-12">
      <SectionHeader n={2} kicker="Gastos" title="Para onde vai o dinheiro">
        Pagamentos efetivamente realizados pela Câmara Municipal em {ano}
        {f.ultimo_mes_com_dado < 12 ? ` (publicados até ${MESES[f.ultimo_mes_com_dado - 1]})` : ''}.
      </SectionHeader>

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Para onde vai cada R$ 100</CardTitle>
            <CardDescription>Clique numa categoria para ver credores e pagamentos dela.</CardDescription>
          </CardHeader>
          <CardContent>
            <EChart
              ariaLabel="Treemap da distribuição do valor pago por macrocategoria"
              height={340}
              build={buildTreemap}
              onClick={(p) => setCategoria((c) => (c === p.name ? null : p.name))}
            />
            <DataTable
              head={['Categoria', 'Valor pago', 'R$ a cada 100']}
              rows={f.por_categoria.map((c) => [c.categoria, brl(c.valor), c.pct.toFixed(1).replace('.', ',')])}
            />
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Top 10 fornecedores</CardTitle>
            <CardDescription>
              Valor pago no ano e % acumulado sobre o total. Folha e encargos (sem credor publicado, {brlCompact(f.pago_credor_nao_informado)}) ficam fora do ranking.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <EChart
              ariaLabel="Barras horizontais dos dez maiores fornecedores por valor pago"
              height={420}
              build={buildTop}
              onClick={(p) => fornecedor.open(p.name)}
            />
            <DataTable
              head={['Fornecedor', 'Pago', '% do total', '% acumulado']}
              rows={f.top_fornecedores.map((x) => [x.fornecedor, brl(x.valor), pct(x.pct), pct(x.pct_acumulado)])}
            />
          </CardContent>
        </Card>
      </div>

      {categoria && <CategoriaDetalhe categoria={categoria} ano={ano} onClose={() => setCategoria(null)} />}

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Empenhado × pago, mês a mês</CardTitle>
          <CardDescription>
            Barras: valor pago. Linha: valor empenhado. Tracejado: média móvel de 3 meses do pago. Meses acima de média + 1,5
            desvio-padrão (≥ {brlCompact(f.limiar_atipico)}) aparecem hachurados e marcados como atípicos. Picos de empenho no início do ano são comuns: despesas contínuas, como a folha, costumam ser empenhadas por estimativa para o exercício inteiro.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Legend
            items={[
              { label: 'Pago', color: 'var(--s1)' },
              { label: 'Pago em mês atípico', color: 'var(--serious)', hatch: true },
              { label: 'Empenhado', color: 'var(--s2)' },
              { label: 'Média móvel 3m', color: 'var(--ink-3)' },
            ]}
          />
          <EChart ariaLabel="Série mensal de valores empenhados e pagos" height={320} build={buildMensal} />
          <DataTable
            head={['Mês', 'Empenhado', 'Liquidado', 'Pago', 'Média móvel 3m', 'Atípico']}
            rows={serie.map((s) => [MESES[s.mes - 1], brl(s.empenhado), brl(s.liquidado), brl(s.pago), brl(s.media_movel_3m), s.atipico ? 'sim' : ''])}
          />
        </CardContent>
      </Card>
    </section>
  )
}

function CategoriaDetalhe({ categoria, ano, onClose }: { categoria: string; ano: number; onClose: () => void }) {
  const exp = useJson<{ items: Expense[] }>('expenses.json')
  const fornecedor = useDrawerParam('fornecedor')
  const itens = useMemo(
    () => (exp.data?.items ?? []).filter((e) => e.ano === ano && e.etapa === 'pagamento' && e.categoria === categoria),
    [exp.data, ano, categoria],
  )
  const porCredor = useMemo(() => {
    const m = new Map<string, number>()
    for (const e of itens) m.set(e.credor, (m.get(e.credor) ?? 0) + e.valor)
    return [...m.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)
  }, [itens])
  const total = itens.reduce((a, e) => a + e.valor, 0)

  return (
    <Card className="mt-4 border-accent">
      <CardHeader className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="kicker">Detalhe da categoria</p>
          <CardTitle className="text-lg">{categoria}</CardTitle>
          <CardDescription>
            {itens.length} pagamentos em {ano} · <span className="tabular">{brl(total)}</span>
          </CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={onClose}>Limpar filtro</Button>
      </CardHeader>
      <CardContent>
        <LoadState loading={exp.loading} error={exp.error} h="h-40">
          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <p className="mb-2 text-sm font-semibold">Principais credores</p>
              <ul className="space-y-1.5 text-sm">
                {porCredor.map(([nome, v]) => (
                  <li key={nome} className="flex items-baseline justify-between gap-3 border-b border-rule pb-1">
                    {nome === 'NÃO INFORMADO NA FONTE' ? (
                      <span className="text-ink-2">Não informado na fonte (folha/encargos)</span>
                    ) : (
                      <button className="cursor-pointer text-left text-accent hover:underline" onClick={() => fornecedor.open(nome)}>
                        {nome}
                      </button>
                    )}
                    <span className="tabular shrink-0">{brl(v)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-2 text-sm font-semibold">Pagamentos mais recentes</p>
              <ul className="max-h-72 space-y-2 overflow-auto text-sm">
                {itens.slice(0, 25).map((e) => (
                  <li key={e.id} className="border-b border-rule pb-1.5">
                    <div className="flex justify-between gap-3">
                      <span className="tabular text-ink-3">{dateBR(e.data)}</span>
                      <span className="tabular font-medium">{brl(e.valor)}</span>
                    </div>
                    <p className="line-clamp-2 text-ink-2">{e.objeto}</p>
                    <Badge variant="outline" className="mt-1" title={e.regra_categoria}>{e.natureza.slice(0, 60)}</Badge>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-ink-3">
                Fonte: <ExternalLink href={itens[0]?.url_fonte ?? '#'}>exportação oficial de pagamentos</ExternalLink>
              </p>
            </div>
          </div>
        </LoadState>
      </CardContent>
    </Card>
  )
}
