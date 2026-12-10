import { useCallback, useDeferredValue, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import type { ColumnDef } from '@tanstack/react-table'
import { Download } from 'lucide-react'
import { useJson } from '@/lib/data'
import { mediana, pagoAte, reais, type CeIndice } from '@/lib/ceara'
import { brl, brlCompact, dateTimeBR, decimalBR, download, int, MESES, MESES_LONGOS, normalize, pct, toCSV } from '@/lib/format'
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, ExternalLink, Input, Segmented } from '@/components/ui'
import { LoadState, SectionHeader, Stat } from '@/components/common'
import { DataTable } from '@/components/DataTable'
import { EChart, baseOption, type Tokens } from '@/components/charts/EChart'

interface Linha {
  slug: string
  nome: string
  populacao: number | null
  pago: number | null // reais, jan–corte
  perCapita: number | null
  variacao: number | null // %
  ultimoMes: number | null
  pessoalPct: number | null
}

const DESTAQUE = 'tiangua'

export function CearaPage() {
  const idx = useJson<CeIndice>('ce/index.json')
  return (
    <>
      <SectionHeader kicker="Ceará" title="Quanto custa cada Câmara Municipal do Ceará">
        As 184 Câmaras prestam contas todo mês ao Tribunal de Contas do Estado (TCE-CE). Aqui estão os valores pagos por cada uma,
        lidos diretamente da API de dados abertos do TCE-CE e comparados no mesmo período e pelo tamanho da população.
      </SectionHeader>
      <LoadState loading={idx.loading} error={idx.error}>
        {idx.data && <Conteudo idx={idx.data} />}
      </LoadState>
    </>
  )
}

function Conteudo({ idx }: { idx: CeIndice }) {
  const anoPadrao = String(idx.exercicios.find((a) => idx.corte_comum[String(a)]) ?? idx.exercicios[0])
  const [ano, setAno] = useState(anoPadrao)
  const [q, setQ] = useState('')
  const qDef = useDeferredValue(q)
  const corte = idx.corte_comum[ano] ?? null
  const periodo = corte ? (corte === 1 ? 'jan' : `jan–${MESES[corte - 1]}`) : ''

  const linhas: Linha[] = useMemo(
    () =>
      idx.municipios.map((m) => {
        const a = m.anos[ano]
        const pago = reais(pagoAte(a, corte))
        const anterior = reais(pagoAte(m.anos[String(Number(ano) - 1)], corte))
        const pagoAno = a?.pago ?? null
        const pessoal = a?.categorias?.['Pessoal/Folha'] ?? null
        return {
          slug: m.slug,
          nome: m.nome,
          populacao: m.populacao,
          pago,
          perCapita: pago != null && m.populacao ? pago / m.populacao : null,
          variacao: pago != null && anterior ? ((pago - anterior) / anterior) * 100 : null,
          ultimoMes: a?.ultimo_mes ?? null,
          pessoalPct: pessoal != null && pagoAno ? (pessoal / pagoAno) * 100 : null,
        }
      }),
    [idx, ano, corte],
  )
  const comparaveis = linhas.filter((l) => l.perCapita != null)
  const ranking = [...comparaveis].sort((a, b) => (b.perCapita ?? 0) - (a.perCapita ?? 0))
  const destaque = linhas.find((l) => l.slug === DESTAQUE)
  const posDestaque = ranking.findIndex((l) => l.slug === DESTAQUE)
  const med = mediana(comparaveis.map((l) => l.perCapita as number))
  const total = comparaveis.reduce((s, l) => s + (l.pago ?? 0), 0)
  const carga = idx.carga.consultas_previstas ? idx.carga.consultas_feitas / idx.carga.consultas_previstas : 1

  const filtradas = useMemo(() => {
    const t = normalize(qDef.trim())
    return t ? linhas.filter((l) => normalize(l.nome).includes(t)) : linhas
  }, [linhas, qDef])

  const colunas = useMemo<ColumnDef<Linha>[]>(
    () => [
      {
        accessorKey: 'nome',
        header: 'Município',
        cell: ({ row }) => (
          <Link to={`/ceara/${row.original.slug}`} className="font-medium text-accent hover:underline">
            {row.original.nome}
          </Link>
        ),
      },
      { accessorKey: 'populacao', header: 'População', meta: { right: true }, cell: ({ getValue }) => <span className="tabular">{int(getValue() as number)}</span> },
      {
        accessorKey: 'pago',
        header: `Pago (${periodo})`,
        meta: { right: true },
        sortUndefined: 'last',
        cell: ({ getValue }) => <span className="tabular">{getValue() == null ? '—' : brl(getValue() as number)}</span>,
      },
      {
        accessorKey: 'perCapita',
        header: 'Por habitante',
        meta: { right: true },
        sortUndefined: 'last',
        cell: ({ getValue }) => <span className="tabular font-semibold">{getValue() == null ? '—' : brl(getValue() as number)}</span>,
      },
      {
        accessorKey: 'variacao',
        header: `vs. ${Number(ano) - 1}`,
        meta: { right: true },
        sortUndefined: 'last',
        cell: ({ getValue }) => {
          const v = getValue() as number | null
          return <span className="tabular">{v == null ? '—' : `${v > 0 ? '+' : ''}${pct(v)}`}</span>
        },
      },
      {
        accessorKey: 'pessoalPct',
        header: 'Pessoal/Folha',
        meta: { right: true },
        sortUndefined: 'last',
        cell: ({ getValue }) => <span className="tabular">{getValue() == null ? '—' : pct(getValue() as number)}</span>,
      },
      {
        accessorKey: 'ultimoMes',
        header: 'Dados até',
        meta: { right: true },
        sortUndefined: 'last',
        cell: ({ getValue }) => {
          const m = getValue() as number | null
          if (!m) return <Badge variant="outline">aguardando coleta</Badge>
          return corte && m < corte ? <Badge variant="warn">{MESES[m - 1]}/{ano}</Badge> : <span className="tabular text-ink-2">{MESES[m - 1]}/{ano}</span>
        },
      },
    ],
    [periodo, ano, corte],
  )

  const exportar = () =>
    download(
      `camaras-ceara-${ano}-${periodo.replace('–', '-')}.csv`,
      toCSV(
        filtradas.map((l) => ({
          ...l,
          pago: l.pago == null ? '' : decimalBR(l.pago),
          perCapita: l.perCapita == null ? '' : decimalBR(l.perCapita),
          variacao: l.variacao == null ? '' : decimalBR(l.variacao),
          pessoalPct: l.pessoalPct == null ? '' : decimalBR(l.pessoalPct),
          ultimoMes: l.ultimoMes ? `${MESES[l.ultimoMes - 1]}/${ano}` : '',
        })) as unknown as Record<string, unknown>[],
        [
          { key: 'nome', label: 'Município' },
          { key: 'populacao', label: 'População (IBGE)' },
          { key: 'pago', label: `Pago ${periodo}/${ano} (R$)` },
          { key: 'perCapita', label: 'Pago por habitante (R$)' },
          { key: 'variacao', label: `Variação vs ${Number(ano) - 1} no mesmo período (%)` },
          { key: 'pessoalPct', label: 'Pessoal/Folha no ano (% do pago)' },
          { key: 'ultimoMes', label: 'Dados até' },
        ],
      ),
    )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          label="Exercício"
          value={ano}
          onChange={setAno}
          options={idx.exercicios.map((a) => ({ value: String(a), label: String(a) }))}
        />
        <p className="text-sm text-ink-2">
          {corte ? (
            <>Comparação de janeiro a <strong className="text-ink">{MESES_LONGOS[corte - 1]}</strong> de {ano}: o último mês já enviado ao TCE-CE por ao menos 80% das Câmaras.</>
          ) : (
            <>Ainda não há dados coletados para {ano}.</>
          )}
        </p>
      </div>

      {carga < 0.999 && (
        <Card className="border-warning">
          <CardContent className="py-4 text-sm sm:py-4">
            <p className="font-semibold">Primeira carga em andamento: {pct(carga * 100)} das consultas feitas</p>
            <p className="mt-1 text-ink-2">
              São {int(idx.carga.consultas_previstas)} consultas à API do TCE-CE (184 Câmaras × 2 anos × 3 tipos de documento) e a API leva
              alguns segundos por resposta. O robô coleta um pouco por dia, começando pelos totais mais recentes de todas as Câmaras; os
              detalhes por credor chegam depois. Câmaras sem dados aparecem como "aguardando coleta".
            </p>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label="Câmaras comparáveis" value={`${int(comparaveis.length)} de ${int(idx.municipios.length)}`} sub={corte ? `com dados até ${MESES_LONGOS[corte - 1]}` : undefined} />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label={`Total pago por elas (${periodo})`} value={brlCompact(total)} sub={brl(total)} />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label="Custo mediano por habitante" value={med == null ? '—' : brl(med)} sub={`metade das Câmaras custa menos que isso (${periodo})`} />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat
              label="Tianguá"
              value={destaque?.perCapita == null ? '—' : `${brl(destaque.perCapita)}/hab.`}
              sub={posDestaque >= 0 ? `${posDestaque + 1}º maior custo por habitante entre ${ranking.length}` : 'aguardando coleta'}
            />
          </CardContent>
        </Card>
      </div>

      {comparaveis.length >= 5 && <Distribuicao linhas={comparaveis} mediana={med} periodo={periodo} ano={ano} />}

      <div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <Input placeholder="Buscar município…" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" aria-label="Buscar município" />
          <Button variant="outline" size="sm" onClick={exportar}>
            <Download className="h-4 w-4" aria-hidden /> Baixar CSV
          </Button>
        </div>
        <DataTable data={filtradas} columns={colunas} sortInicial={[{ id: 'perCapita', desc: true }]} pageSize={50} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Como ler e de onde vêm os números</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-ink-2">
          <p>
            <strong className="text-ink">Fonte:</strong> balancete da despesa orçamentária enviado por cada Câmara ao SIM do TCE-CE (
            <ExternalLink href={idx.fontes.tce}>documentação da API</ExternalLink>). "Pago" é o valor pago no exercício, já descontados os
            estornos, acumulado de janeiro até o mês de corte. Restos a pagar de anos anteriores não entram.
          </p>
          <p>
            <strong className="text-ink">Mesmo período para todas:</strong> as Câmaras enviam a prestação de contas em ritmos diferentes. Por
            isso a comparação usa o mesmo mês de corte para todas; quem ainda não enviou até ele fica fora do ranking (marcado em amarelo).
          </p>
          <p>
            <strong className="text-ink">Por habitante:</strong> divide pelo número de moradores da estimativa mais recente do IBGE. Custo por
            habitante não mede eficiência: Câmaras de cidades pequenas têm custos fixos (vereadores, servidores, sede) diluídos em menos gente.
          </p>
          <p>
            <strong className="text-ink">Tianguá</strong> também tem uma página própria, com dados do portal da Câmara; lá os valores podem
            diferir um pouco destes, porque o portal registra pagamentos pela data e o TCE pelo mês de referência da prestação de contas.
          </p>
          <p className="text-xs text-ink-3">Índice gerado em {dateTimeBR(idx.gerado_em)}.</p>
        </CardContent>
      </Card>
    </div>
  )
}

function passoBonito(bruto: number) {
  const opcoes = [1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500]
  return opcoes.find((o) => o >= bruto) ?? 1000
}

function Distribuicao({ linhas, mediana: med, periodo, ano }: { linhas: Linha[]; mediana: number | null; periodo: string; ano: string }) {
  const { bins, passo, destaque } = useMemo(() => {
    const vals = linhas.map((l) => l.perCapita as number)
    const max = Math.max(...vals)
    const passo = passoBonito(max / 18)
    const n = Math.floor(max / passo) + 1
    const bins = Array.from({ length: n }, (_, i) => ({ de: i * passo, ate: (i + 1) * passo, nomes: [] as string[] }))
    for (const l of linhas) bins[Math.min(n - 1, Math.floor((l.perCapita as number) / passo))].nomes.push(l.nome)
    return { bins, passo, destaque: linhas.find((l) => l.slug === DESTAQUE) }
  }, [linhas])

  const build = useCallback(
    (t: Tokens) => {
      const pos = (v: number) => Math.min(bins.length - 1, Math.floor(v / passo))
      // os dois rótulos ficam no topo: cada um cresce para o lado oposto ao do outro, sem se sobrepor
      const tiangua = destaque?.perCapita
      const tianguaAEsquerda = tiangua != null && med != null && tiangua <= med
      const lado = (esquerda: boolean) => ({ align: esquerda ? 'right' : 'left', padding: esquerda ? [0, 4, 0, 0] : [0, 0, 0, 4] })
      const marcas = [
        ...(med != null ? [{ xAxis: pos(med), name: 'Mediana', lineStyle: { color: t.ink3, type: 'dashed', width: 2 }, label: { formatter: `mediana ${brl(med)}`, color: t.ink2, ...lado(!tianguaAEsquerda && tiangua != null) } }] : []),
        ...(tiangua != null ? [{ xAxis: pos(tiangua), name: 'Tianguá', lineStyle: { color: t.ink, type: 'solid', width: 2 }, label: { formatter: `Tianguá ${brl(tiangua)}`, color: t.ink, fontWeight: 600, ...lado(tianguaAEsquerda) } }] : []),
      ]
      return {
        ...baseOption(t),
        grid: { left: 8, right: 16, top: 40, bottom: 30, containLabel: true },
        tooltip: {
          ...baseOption(t).tooltip,
          formatter: (p: { dataIndex: number }) => {
            const b = bins[p.dataIndex]
            const lista = b.nomes.length <= 8 ? `<br/>${b.nomes.join(', ')}` : ''
            return `<b>${brl(b.de)} a ${brl(b.ate)} por habitante</b><br/>${b.nomes.length} Câmara${b.nomes.length === 1 ? '' : 's'}${lista}`
          },
        },
        xAxis: {
          type: 'category',
          data: bins.map((b) => `${Math.round(b.de)}`),
          name: 'R$ por habitante',
          nameLocation: 'middle',
          nameGap: 28,
          nameTextStyle: { color: t.ink3 },
          axisLine: { lineStyle: { color: t.axis } },
          axisTick: { show: false },
          axisLabel: { color: t.ink3, interval: 1 },
        },
        yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: t.grid } }, axisLabel: { color: t.ink3 } },
        series: [
          {
            type: 'bar',
            barCategoryGap: '8%',
            data: bins.map((b) => b.nomes.length),
            itemStyle: { color: t.series[0], borderRadius: [4, 4, 0, 0] },
            markLine: { symbol: 'none', silent: true, data: marcas, label: { position: 'end' } },
          },
        ],
      }
    },
    [bins, passo, med, destaque],
  )

  return (
    <Card>
      <CardHeader>
        <CardTitle>Como as Câmaras se distribuem no custo por habitante</CardTitle>
        <CardDescription>
          Quantas Câmaras pagaram cada faixa de valor por morador ({periodo}/{ano}). Faixas de {brl(passo)}. Passe o mouse para ver os municípios.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <EChart ariaLabel="Histograma do custo por habitante das Câmaras Municipais do Ceará" height={300} build={build} />
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-ink-2 hover:text-ink">Ver dados em tabela</summary>
          <table className="tabular mt-2 w-full text-xs">
            <thead className="text-left text-ink-3">
              <tr><th className="py-1">Faixa (R$/hab.)</th><th className="py-1 text-right">Câmaras</th></tr>
            </thead>
            <tbody>
              {bins.map((b) => (
                <tr key={b.de} className="border-t border-rule">
                  <td className="py-1">{brl(b.de)} a {brl(b.ate)}</td>
                  <td className="py-1 text-right">{b.nomes.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </CardContent>
    </Card>
  )
}
