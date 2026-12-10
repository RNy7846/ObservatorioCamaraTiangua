import { useCallback, useDeferredValue, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import type { ColumnDef } from '@tanstack/react-table'
import { ArrowLeft, Download } from 'lucide-react'
import { useJson } from '@/lib/data'
import { reais, ROTULO_ELEMENTO, type CeEmpenho, type CeIndice, type CeMunicipio } from '@/lib/ceara'
import { brl, brlCompact, dateBR, dateTimeBR, decimalBR, download, int, MESES, MESES_LONGOS, normalize, pct, toCSV } from '@/lib/format'
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, ExternalLink, Input, Segmented } from '@/components/ui'
import { Legend, LoadState, Stat } from '@/components/common'
import { DataTable } from '@/components/DataTable'
import { EChart, baseOption, type Tokens } from '@/components/charts/EChart'
import { CATEGORIAS } from '@/sections/MoneySection'
import { ComprasAtipicas } from '@/components/ComprasAtipicas'

const TCE_API = 'https://api.tce.ce.gov.br/index.php/sim/1_0'
const nMeses = (n: number) => `${n} ${n === 1 ? 'mês' : 'meses'}`

export function CamaraCearaPage() {
  const { slug = '' } = useParams()
  const idx = useJson<CeIndice>('ce/index.json')
  const entrada = idx.data?.municipios.find((m) => m.slug === slug)
  return (
    <LoadState loading={idx.loading} error={idx.error}>
      {idx.data && !entrada ? (
        <Card>
          <CardContent className="py-6 text-sm">
            Município não encontrado. <Link to="/ceara" className="text-accent hover:underline">Ver as Câmaras da Serra da Ibiapaba</Link>
          </CardContent>
        </Card>
      ) : (
        entrada && idx.data && <Detalhe key={entrada.ibge} ibge={entrada.ibge} idx={idx.data} />
      )}
    </LoadState>
  )
}

function Seletor({ idx, atual }: { idx: CeIndice; atual: string }) {
  const navigate = useNavigate()
  const [v, setV] = useState('')
  const ir = (texto: string) => {
    const alvo = idx.municipios.find((m) => normalize(m.nome) === normalize(texto.trim()))
    if (alvo && alvo.slug !== atual) {
      setV('')
      navigate(`/ceara/${alvo.slug}`)
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        ir(v)
      }}
    >
      <Input
        list="lista-municipios-ce"
        placeholder="Trocar de município…"
        aria-label="Trocar de município"
        value={v}
        onChange={(e) => {
          setV(e.target.value)
          ir(e.target.value)
        }}
        className="w-60"
      />
      <datalist id="lista-municipios-ce">
        {idx.municipios.map((m) => (
          <option key={m.ibge} value={m.nome} />
        ))}
      </datalist>
    </form>
  )
}

function Detalhe({ ibge, idx }: { ibge: string; idx: CeIndice }) {
  const det = useJson<CeMunicipio>(`ce/m/${ibge}.json`)
  const entrada = idx.municipios.find((m) => m.ibge === ibge)!
  const anos = idx.exercicios.map(String)
  const anoPadrao = anos.find((a) => entrada.anos[a]?.ultimo_mes) ?? anos[0]
  const [ano, setAno] = useState(anoPadrao)

  return (
    <div className="space-y-6">
      <div>
        <Link to="/ceara" className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
          <ArrowLeft className="h-4 w-4" aria-hidden /> Câmaras da Serra da Ibiapaba
        </Link>
        <div className="mt-2 flex flex-wrap items-end justify-between gap-3 border-t-2 border-ink pt-3">
          <div>
            <p className="kicker">Câmara Municipal · Serra da Ibiapaba</p>
            <h2 className="section-title mt-1 text-2xl sm:text-3xl">{entrada.nome}</h2>
            <p className="mt-1 text-sm text-ink-2">
              {entrada.populacao ? `${int(entrada.populacao)} habitantes (IBGE ${entrada.populacao_ano})` : 'População não informada'}
              {entrada.orgao && <> · órgão {entrada.orgao.codigo} no SIM: “{entrada.orgao.nome}”</>}
            </p>
          </div>
          <Seletor idx={idx} atual={entrada.slug} />
        </div>
      </div>

      {entrada.slug === 'tiangua' && (
        <Card className="border-accent">
          <CardContent className="py-4 text-sm sm:py-4">
            Tianguá tem o <strong>perfil completo</strong> do Observatório: vereadores, leis, presença e votos, com dados do portal da Câmara.{' '}
            <Link to="/" className="font-semibold text-accent hover:underline">Abrir o painel de Tianguá →</Link>
            <p className="mt-2 text-ink-2">
              Os valores podem diferir dos do painel: lá conta a data do pagamento no portal da Câmara; aqui, o mês de
              referência em que a Câmara declarou a despesa ao TCE-CE (SIM). É a mesma base usada para todas as Câmaras da região.
            </p>
          </CardContent>
        </Card>
      )}

      <Segmented label="Exercício" value={ano} onChange={setAno} options={anos.map((a) => ({ value: a, label: a }))} />

      <LoadState loading={det.loading} error={det.error}>
        {det.data && <Financas d={det.data} ano={ano} />}
      </LoadState>
    </div>
  )
}

function Financas({ d, ano }: { d: CeMunicipio; ano: string }) {
  const r = d.resumo.anos[ano]
  const ult = r?.ultimo_mes ?? null
  const pop = d.municipio.populacao
  const comp = ano === Object.keys(d.resumo.anos).sort().at(-1) ? d.resumo.comparacao_ano_anterior : null
  const meses = r?.meses ?? []
  const consultados = meses.filter((m) => m.consultado).length
  const cob = r?.credores.cobertura
  const orgao = d.orgao[ano]
  const urlBalancete = ult && orgao
    ? `${TCE_API}/balancete_despesa_orcamentaria.json?codigo_municipio=${d.municipio.tce}&exercicio_orcamento=${ano}00&codigo_orgao=${orgao.codigo}&data_referencia=${ano}${String(ult).padStart(2, '0')}`
    : null

  if (!r || !ult || !r.acumulado) {
    return (
      <Card>
        <CardContent className="py-6 text-sm text-ink-2">
          Ainda não há balancete de {ano} desta Câmara no Observatório.{' '}
          {consultados > 0
            ? `Já consultamos ${consultados} ${consultados === 1 ? 'mês' : 'meses'} e o TCE-CE não tinha dados enviados.`
            : 'A primeira carga ainda não chegou a este município; o robô coleta um pouco por dia.'}
        </CardContent>
      </Card>
    )
  }
  const acc = r.acumulado
  const pago = reais(acc.pago)!
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label={`Pago em ${ano} (até ${MESES_LONGOS[ult - 1]})`} value={brlCompact(pago)} sub={brl(pago)} />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label="Custo por habitante" value={pop ? brl(pago / pop) : '—'} sub={pop ? `${int(pop)} moradores` : undefined} />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat
              label={comp ? `vs. ${Number(ano) - 1} (${comp.periodo})` : 'Comparação com o ano anterior'}
              value={comp ? `${comp.variacao > 0 ? '+' : ''}${pct(comp.variacao * 100)}` : '—'}
              sub={comp ? `${brlCompact(reais(comp.pago_anterior)!)} no mesmo período` : 'balancete do mesmo mês ainda não coletado'}
            />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4 sm:py-4">
            <Stat label="Empenhado (comprometido)" value={brlCompact(reais(acc.empenhado)!)} sub={`liquidado: ${brlCompact(reais(acc.liquidado)!)}`} />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 text-xs text-ink-2 sm:py-3">
          <span>
            <strong className="text-ink">Cobertura {ano}:</strong> balancete de {nMeses(meses.filter((m) => m.com_dados).length)}
            {cob && <> · empenhos de {nMeses(cob.meses_empenhos)} · pagamentos de {nMeses(cob.meses_pagamentos)}</>}
          </span>
          <span>Atualizado em {dateTimeBR(d.atualizado_em)}</span>
          {urlBalancete && <ExternalLink href={urlBalancete}>Ver a resposta oficial do TCE-CE</ExternalLink>}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-5">
        <Categorias r={r} className="lg:col-span-3" />
        <Credores r={r} className="lg:col-span-2" />
      </div>
      <Mensal r={r} ano={ano} />
      <Empenhos d={d} ano={ano} />
      <ComprasAtipicas ibge={d.municipio.ibge} />
    </>
  )
}

function Categorias({ r, className }: { r: NonNullable<CeMunicipio['resumo']['anos'][string]>; className?: string }) {
  const total = Object.values(r.categorias ?? {}).reduce((a, b) => a + b, 0)
  const cats = Object.entries(r.categorias ?? {})
    .filter(([, v]) => v > 0)
    .map(([categoria, v]) => ({ categoria, valor: v / 100, pct: (v / total) * 100 }))
  const build = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      tooltip: {
        ...baseOption(t).tooltip,
        formatter: (p: { name: string; value: number; data: { pct: number } }) =>
          `<b>${p.name}</b><br/>${brl(p.value)}<br/>R$ ${p.data.pct.toFixed(1).replace('.', ',')} de cada R$ 100`,
      },
      series: [
        {
          type: 'treemap', roam: false, nodeClick: false, breadcrumb: { show: false }, width: '100%', height: '100%', top: 0, left: 0,
          itemStyle: { borderColor: t.surface, borderWidth: 2, gapWidth: 2, borderRadius: 4 },
          label: {
            show: true, color: '#fff', fontSize: 13, fontWeight: 600, overflow: 'truncate', ellipsis: '…',
            formatter: (p: { name: string; data: { pct: number } }) => `${p.name}\n{v|R$ ${p.data.pct.toFixed(1).replace('.', ',')} de cada 100}`,
            rich: { v: { fontSize: 12, fontWeight: 400, color: '#fff', padding: [4, 0, 0, 0] } },
          },
          data: cats.map((c) => {
            const i = CATEGORIAS.indexOf(c.categoria)
            const escuro = i === 3 ? '#0b0b0b' : '#fff'
            return {
              name: c.categoria, value: c.valor, pct: c.pct,
              itemStyle: { color: t.series[i >= 0 ? i : 7] },
              label: c.pct >= 10 ? { color: escuro } : { color: escuro, show: c.pct >= 2.5, fontSize: 11, formatter: '{b}' },
            }
          }),
        },
      ],
    }),
    [cats],
  )
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Para onde vai cada R$ 100</CardTitle>
        <CardDescription>Valor pago no ano por categoria, pelo elemento de despesa do balancete.</CardDescription>
      </CardHeader>
      <CardContent>
        <EChart ariaLabel="Treemap do valor pago por categoria" height={320} build={build} />
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-ink-2 hover:text-ink">Ver por elemento de despesa</summary>
          <table className="tabular mt-2 w-full text-xs">
            <thead className="text-left text-ink-3">
              <tr><th className="py-1">Elemento</th><th className="py-1">Categoria</th><th className="py-1 text-right">Pago</th></tr>
            </thead>
            <tbody>
              {(r.elementos ?? []).map((e) => (
                <tr key={e.elemento} className="border-t border-rule">
                  <td className="py-1">{e.elemento} {ROTULO_ELEMENTO[e.elemento] ? `– ${ROTULO_ELEMENTO[e.elemento]}` : ''}</td>
                  <td className="py-1">{e.categoria}</td>
                  <td className="py-1 text-right">{brl(e.pago / 100)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </CardContent>
    </Card>
  )
}

function Credores({ r, className }: { r: NonNullable<CeMunicipio['resumo']['anos'][string]>; className?: string }) {
  const c = r.credores
  const top = c.top.filter((x) => x.pago > 0).slice(0, 10)
  const max = top[0]?.pago ?? 0
  const semDetalhe = !c.cobertura.meses_pagamentos
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle>Quem mais recebeu</CardTitle>
        <CardDescription>
          Soma dos pagamentos por credor, ligando cada pagamento ao empenho. CPF aparece mascarado (LGPD); CNPJ, completo.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {semDetalhe || !top.length ? (
          <p className="text-sm text-ink-2">
            Os pagamentos e empenhos detalhados desta Câmara ainda não foram coletados. O robô baixa primeiro os totais de todas as Câmaras e
            depois os detalhes por credor.
          </p>
        ) : (
          <>
            <ol className="space-y-2.5">
              {top.map((x) => (
                <li key={x.doc ?? x.credor}>
                  <div className="flex items-baseline justify-between gap-3 text-sm">
                    <span className="min-w-0 truncate" title={x.credor}>{x.credor}</span>
                    <span className="tabular shrink-0 font-medium">{brlCompact(x.pago / 100)}</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-surface-2">
                    <div className="h-2 rounded-full" style={{ width: `${(x.pago / max) * 100}%`, background: 'var(--s1)' }} />
                  </div>
                  <p className="tabular mt-0.5 text-xs text-ink-3">{x.doc ?? 'documento não informado'} · {x.empenhos} empenho{x.empenhos === 1 ? '' : 's'}</p>
                </li>
              ))}
            </ol>
            {c.pago_sem_empenho_identificado > 0 && (
              <p className="mt-3 text-xs text-ink-3">
                {brl(c.pago_sem_empenho_identificado / 100)} pagos em empenhos de meses ainda não coletados (ou empenhados por estimativa, como
                a folha) ficam fora deste ranking.
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}

function Mensal({ r, ano }: { r: NonNullable<CeMunicipio['resumo']['anos'][string]>; ano: string }) {
  const meses = r.meses.filter((m) => m.mes <= (r.ultimo_mes ?? 12))
  const build = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      tooltip: {
        ...baseOption(t).tooltip,
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: t.axis } },
        valueFormatter: (v: number | null) => (v == null ? 'não coletado' : brl(v)),
      },
      xAxis: {
        type: 'category',
        data: meses.map((m) => MESES[m.mes - 1]),
        axisLine: { lineStyle: { color: t.axis } },
        axisTick: { show: false },
        axisLabel: { color: t.ink3 },
      },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: t.grid } }, axisLabel: { color: t.ink3, formatter: (v: number) => brlCompact(v).replace('R$ ', '') } },
      series: [
        { name: 'Pago', type: 'bar', barMaxWidth: 28, data: meses.map((m) => reais(m.pago)), itemStyle: { color: t.series[0], borderRadius: [4, 4, 0, 0] } },
        {
          name: 'Empenhado', type: 'line', data: meses.map((m) => reais(m.empenhado)), connectNulls: false,
          lineStyle: { width: 2, color: t.series[1] }, itemStyle: { color: t.series[1], borderColor: t.surface, borderWidth: 2 }, symbolSize: 8,
        },
      ],
    }),
    [meses],
  )
  const faltando = meses.filter((m) => !m.com_dados).map((m) => MESES[m.mes - 1])
  return (
    <Card>
      <CardHeader>
        <CardTitle>Empenhado × pago, mês a mês</CardTitle>
        <CardDescription>
          Barras: pago no mês. Linha: empenhado no mês (descontadas as anulações). Picos de empenho em janeiro são comuns: a folha costuma ser
          empenhada por estimativa para o ano inteiro.
          {faltando.length > 0 && ` Sem dado coletado ainda: ${faltando.join(', ')}/${ano}.`}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Legend items={[{ label: 'Pago', color: 'var(--s1)' }, { label: 'Empenhado', color: 'var(--s2)' }]} />
        <EChart ariaLabel="Série mensal de valores empenhados e pagos" height={300} build={build} />
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-ink-2 hover:text-ink">Ver dados em tabela</summary>
          <table className="tabular mt-2 w-full text-xs">
            <thead className="text-left text-ink-3">
              <tr><th className="py-1">Mês</th><th className="py-1 text-right">Empenhado</th><th className="py-1 text-right">Liquidado</th><th className="py-1 text-right">Pago</th></tr>
            </thead>
            <tbody>
              {meses.map((m) => (
                <tr key={m.mes} className="border-t border-rule">
                  <td className="py-1">{MESES[m.mes - 1]}</td>
                  <td className="py-1 text-right">{m.com_dados ? brl(reais(m.empenhado)) : 'não coletado'}</td>
                  <td className="py-1 text-right">{m.com_dados ? brl(reais(m.liquidado)) : ''}</td>
                  <td className="py-1 text-right">{m.com_dados ? brl(reais(m.pago)) : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </CardContent>
    </Card>
  )
}

type LinhaEmpenho = CeEmpenho & { pagoReais: number; valorReais: number }

function Empenhos({ d, ano }: { d: CeMunicipio; ano: string }) {
  const [q, setQ] = useState('')
  const qDef = useDeferredValue(q)
  const linhas = useMemo<LinhaEmpenho[]>(() => {
    const pago = new Map<string, number>()
    for (const [k, mapa] of Object.entries(d.pagamentos ?? {})) {
      if (!k.startsWith(ano)) continue
      for (const [emp, v] of Object.entries(mapa ?? {})) pago.set(emp, (pago.get(emp) ?? 0) + v)
    }
    return Object.entries(d.empenhos ?? {})
      .filter(([k]) => k.startsWith(ano))
      .flatMap(([, lista]) => lista ?? [])
      .map((e) => ({ ...e, valorReais: e.valor / 100, pagoReais: (pago.get(e.k) ?? 0) / 100 }))
  }, [d, ano])
  const filtradas = useMemo(() => {
    const t = normalize(qDef.trim())
    return t ? linhas.filter((e) => normalize(`${e.credor} ${e.historico} ${e.doc ?? ''}`).includes(t)) : linhas
  }, [linhas, qDef])

  const colunas = useMemo<ColumnDef<LinhaEmpenho>[]>(
    () => [
      { accessorKey: 'data', header: 'Data', cell: ({ getValue }) => <span className="tabular whitespace-nowrap">{dateBR(getValue() as string)}</span> },
      {
        accessorKey: 'credor',
        header: 'Credor',
        cell: ({ row }) => (
          <div className="min-w-48">
            <p className="font-medium">{row.original.credor}</p>
            <p className="tabular text-xs text-ink-3">{row.original.doc ?? '—'}</p>
          </div>
        ),
      },
      {
        accessorKey: 'historico',
        header: 'Histórico',
        enableSorting: false,
        cell: ({ row }) => (
          <div className="min-w-64 max-w-md">
            <p className="line-clamp-2 text-ink-2" title={row.original.historico}>{row.original.historico}</p>
            <Badge variant="outline" className="mt-1">{row.original.categoria ?? row.original.elemento}</Badge>
          </div>
        ),
      },
      { accessorKey: 'valorReais', header: 'Empenhado', meta: { right: true }, cell: ({ getValue }) => <span className="tabular">{brl(getValue() as number)}</span> },
      { accessorKey: 'pagoReais', header: 'Pago', meta: { right: true }, cell: ({ getValue }) => <span className="tabular">{brl(getValue() as number)}</span> },
    ],
    [],
  )

  if (!linhas.length) return null
  const exportar = () =>
    download(
      `empenhos-camara-${d.municipio.slug}-${ano}.csv`,
      toCSV(
        filtradas.map((e) => ({ ...e, data: dateBR(e.data), valorReais: decimalBR(e.valorReais), pagoReais: decimalBR(e.pagoReais) })) as unknown as Record<string, unknown>[],
        [
          { key: 'data', label: 'Data do empenho' },
          { key: 'credor', label: 'Credor' },
          { key: 'doc', label: 'CPF/CNPJ (CPF mascarado)' },
          { key: 'elemento', label: 'Elemento de despesa' },
          { key: 'categoria', label: 'Categoria' },
          { key: 'historico', label: 'Histórico' },
          { key: 'valorReais', label: 'Empenhado (R$)' },
          { key: 'pagoReais', label: 'Pago (R$)' },
          { key: 'licitacao', label: 'Processo licitatório' },
          { key: 'contrato', label: 'Contrato' },
        ],
      ),
    )
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold">Empenhos de {ano}</h3>
          <p className="text-sm text-ink-2">Cada compromisso de gasto com o credor e quanto já foi pago dele. {int(linhas.length)} empenhos coletados.</p>
        </div>
        <div className="flex gap-2">
          <Input placeholder="Buscar credor ou histórico…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" aria-label="Buscar empenho" />
          <Button variant="outline" size="sm" onClick={exportar}>
            <Download className="h-4 w-4" aria-hidden /> CSV
          </Button>
        </div>
      </div>
      <DataTable data={filtradas} columns={colunas} sortInicial={[{ id: 'valorReais', desc: true }]} />
    </div>
  )
}
