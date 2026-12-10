import { useDeferredValue, useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Download } from 'lucide-react'
import type { Contract, Expense } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { brl, dateBR, decimalBR, download, int, normalize, toCSV } from '@/lib/format'
import { Badge, Button, Input, NativeSelect, Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui'
import { LoadState, SectionHeader } from '@/components/common'
import { DataTable } from '@/components/DataTable'
import { CATEGORIAS } from '@/sections/MoneySection'
import { ComprasAtipicas } from '@/components/ComprasAtipicas'

const ETAPA: Record<string, string> = { empenho: 'Empenho', liquidacao: 'Liquidação', pagamento: 'Pagamento' }

export function ExplorarPage() {
  return (
    <>
      <SectionHeader n={5} kicker="Explorador de dados" title="Todas as despesas e contratos">
        Tabelas completas com busca, filtro de valor mínimo e download do recorte filtrado em CSV (separador “;”, compatível com Excel).
      </SectionHeader>
      <Tabs defaultValue="despesas">
        <TabsList>
          <TabsTrigger value="despesas">Despesas</TabsTrigger>
          <TabsTrigger value="contratos">Contratos</TabsTrigger>
          <TabsTrigger value="precos">Compras fora do padrão</TabsTrigger>
        </TabsList>
        <TabsContent value="despesas" className="pt-4">
          <Despesas />
        </TabsContent>
        <TabsContent value="contratos" className="pt-4">
          <Contratos />
        </TabsContent>
        <TabsContent value="precos" className="pt-4">
          <ComprasAtipicas ibge="2313401" />
        </TabsContent>
      </Tabs>
    </>
  )
}

function useFiltros() {
  const [q, setQ] = useState('')
  const dq = useDeferredValue(q)
  const [minimo, setMinimo] = useState('')
  const min = Number(minimo.replace(/\./g, '').replace(',', '.')) || 0
  return { q, setQ, termo: normalize(dq.trim()), minimo, setMinimo, min }
}

function Despesas() {
  const f = useJson<{ items: Expense[] }>('expenses.json')
  const { q, setQ, termo, minimo, setMinimo, min } = useFiltros()
  const [etapa, setEtapa] = useState('pagamento')
  const [ano, setAno] = useState('')
  const [cat, setCat] = useState('')
  const { open } = useDrawerParam('fornecedor')

  const anos = useMemo(() => [...new Set((f.data?.items ?? []).map((e) => e.ano))].sort((a, b) => b - a), [f.data])
  const rows = useMemo(
    () =>
      (f.data?.items ?? []).filter(
        (e) =>
          (!etapa || e.etapa === etapa) &&
          (!ano || String(e.ano) === ano) &&
          (!cat || e.categoria === cat) &&
          e.valor >= min &&
          (!termo || normalize(`${e.credor} ${e.objeto} ${e.numero}`).includes(termo)),
      ),
    [f.data, etapa, ano, cat, min, termo],
  )
  const total = useMemo(() => rows.reduce((s, e) => s + e.valor, 0), [rows])

  const columns = useMemo<ColumnDef<Expense>[]>(
    () => [
      { accessorKey: 'data', header: 'Data', cell: (c) => <span className="tabular whitespace-nowrap">{dateBR(c.getValue<string>())}</span> },
      { accessorKey: 'etapa', header: 'Etapa', cell: (c) => ETAPA[c.getValue<string>()] },
      {
        accessorKey: 'credor',
        header: 'Credor',
        cell: (c) => (
          <button className="cursor-pointer text-left hover:underline" onClick={() => open(c.row.original.credor)}>
            {c.row.original.credor}
            {c.row.original.documento && <span className="tabular block text-xs text-ink-3">{c.row.original.documento}</span>}
          </button>
        ),
      },
      { accessorKey: 'objeto', header: 'Objeto', enableSorting: false, cell: (c) => <span className="line-clamp-3 min-w-64">{c.getValue<string>()}</span> },
      { accessorKey: 'categoria', header: 'Categoria', cell: (c) => <Badge variant="outline">{c.getValue<string>()}</Badge> },
      { accessorKey: 'valor', header: 'Valor', meta: { right: true }, cell: (c) => <span className="tabular whitespace-nowrap">{brl(c.getValue<number>())}</span> },
      {
        id: 'fonte',
        header: 'Fonte',
        enableSorting: false,
        cell: (c) => (
          <a href={c.row.original.url_fonte} target="_blank" rel="noopener noreferrer" className="text-xs text-accent hover:underline">Oficial</a>
        ),
      },
    ],
    [open],
  )

  const csv = () =>
    download(
      `despesas_camara_tiangua${ano ? '_' + ano : ''}.csv`,
      toCSV(rows.map((e) => ({ ...e, valor: decimalBR(e.valor) })) as unknown as Record<string, unknown>[], [
        { key: 'data', label: 'data' },
        { key: 'etapa', label: 'etapa' },
        { key: 'numero', label: 'numero' },
        { key: 'credor', label: 'credor' },
        { key: 'documento', label: 'cpf_cnpj_publicado' },
        { key: 'objeto', label: 'objeto' },
        { key: 'natureza', label: 'natureza' },
        { key: 'categoria', label: 'categoria' },
        { key: 'valor', label: 'valor' },
        { key: 'url_fonte', label: 'url_fonte' },
      ]),
    )

  return (
    <LoadState loading={f.loading} error={f.error} h="h-96">
      <Filtros q={q} setQ={setQ} minimo={minimo} setMinimo={setMinimo} placeholder="Buscar por credor ou objeto">
        <NativeSelect aria-label="Etapa" value={etapa} onChange={(e) => setEtapa(e.target.value)}>
          <option value="">Todas as etapas</option>
          {Object.entries(ETAPA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </NativeSelect>
        <NativeSelect aria-label="Ano" value={ano} onChange={(e) => setAno(e.target.value)}>
          <option value="">Todos os anos</option>
          {anos.map((a) => <option key={a}>{a}</option>)}
        </NativeSelect>
        <NativeSelect aria-label="Categoria" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="">Todas as categorias</option>
          {CATEGORIAS.map((c) => <option key={c}>{c}</option>)}
        </NativeSelect>
      </Filtros>
      <Resumo n={rows.length} total={total} onCsv={csv} />
      <DataTable data={rows} columns={columns} sortInicial={[{ id: 'data', desc: true }]} />
    </LoadState>
  )
}

function Contratos() {
  const f = useJson<{ items: Contract[] }>('contracts.json')
  const { q, setQ, termo, minimo, setMinimo, min } = useFiltros()
  const [sit, setSit] = useState('')
  const rows = useMemo(
    () =>
      (f.data?.items ?? []).filter(
        (c) =>
          (!sit || (sit === 'vigente') === c.vigente) &&
          (c.valor_atualizado || c.valor_original) >= min &&
          (!termo || normalize(`${c.fornecedor} ${c.objeto} ${c.numero}`).includes(termo)),
      ),
    [f.data, sit, min, termo],
  )
  const total = useMemo(() => rows.reduce((s, c) => s + (c.valor_atualizado || c.valor_original), 0), [rows])
  const { open } = useDrawerParam('fornecedor')

  const columns = useMemo<ColumnDef<Contract>[]>(
    () => [
      { accessorKey: 'numero', header: 'Nº', cell: (c) => <span className="tabular whitespace-nowrap">{c.getValue<string>()}</span> },
      {
        accessorKey: 'vigencia_inicio',
        header: 'Vigência',
        cell: (c) => (
          <span className="tabular whitespace-nowrap">
            {dateBR(c.row.original.vigencia_inicio)} → {dateBR(c.row.original.vigencia_fim)}
            <br />
            {c.row.original.vigente ? <Badge variant="ok">Vigente</Badge> : <Badge variant="outline">Encerrado</Badge>}
          </span>
        ),
      },
      {
        accessorKey: 'fornecedor',
        header: 'Fornecedor',
        cell: (c) => (
          <button className="cursor-pointer text-left hover:underline" onClick={() => open(c.row.original.fornecedor)}>
            {c.row.original.fornecedor}
            {c.row.original.documento && <span className="tabular block text-xs text-ink-3">{c.row.original.documento}</span>}
          </button>
        ),
      },
      { accessorKey: 'objeto', header: 'Objeto', enableSorting: false, cell: (c) => <span className="line-clamp-3 min-w-64">{c.getValue<string>()}</span> },
      { accessorKey: 'modalidade', header: 'Modalidade' },
      {
        id: 'valor',
        accessorFn: (r) => r.valor_atualizado || r.valor_original,
        header: 'Valor',
        meta: { right: true },
        cell: (c) => <span className="tabular whitespace-nowrap">{brl(c.getValue<number>())}</span>,
      },
      {
        id: 'fonte',
        header: 'Fonte',
        enableSorting: false,
        cell: (c) => (
          <a href={c.row.original.url} target="_blank" rel="noopener noreferrer" className="text-xs text-accent hover:underline">
            {c.row.original.url_tipo === 'detalhe' ? 'Oficial' : 'Consulta'}
          </a>
        ),
      },
    ],
    [open],
  )

  const csv = () =>
    download(
      'contratos_camara_tiangua.csv',
      toCSV(
        rows.map((c) => ({ ...c, valor_original: decimalBR(c.valor_original), valor: decimalBR(c.valor_atualizado || c.valor_original), vigente: c.vigente ? 'sim' : 'não' })) as unknown as Record<string, unknown>[],
        [
          { key: 'numero', label: 'numero' },
          { key: 'data', label: 'data' },
          { key: 'vigencia_inicio', label: 'vigencia_inicio' },
          { key: 'vigencia_fim', label: 'vigencia_fim' },
          { key: 'vigente', label: 'vigente' },
          { key: 'fornecedor', label: 'fornecedor' },
          { key: 'documento', label: 'cpf_cnpj_publicado' },
          { key: 'objeto', label: 'objeto' },
          { key: 'modalidade', label: 'modalidade' },
          { key: 'valor_original', label: 'valor_original' },
          { key: 'valor', label: 'valor_atualizado' },
          { key: 'url', label: 'url' },
        ],
      ),
    )

  return (
    <LoadState loading={f.loading} error={f.error} h="h-96">
      <Filtros q={q} setQ={setQ} minimo={minimo} setMinimo={setMinimo} placeholder="Buscar por fornecedor ou objeto">
        <NativeSelect aria-label="Situação" value={sit} onChange={(e) => setSit(e.target.value)}>
          <option value="">Todos</option>
          <option value="vigente">Vigentes</option>
          <option value="encerrado">Encerrados</option>
        </NativeSelect>
      </Filtros>
      <Resumo n={rows.length} total={total} onCsv={csv} />
      <DataTable data={rows} columns={columns} sortInicial={[{ id: 'vigencia_inicio', desc: true }]} />
    </LoadState>
  )
}

function Filtros({
  q,
  setQ,
  minimo,
  setMinimo,
  placeholder,
  children,
}: {
  q: string
  setQ: (v: string) => void
  minimo: string
  setMinimo: (v: string) => void
  placeholder: string
  children?: React.ReactNode
}) {
  return (
    <div className="mb-3 flex flex-wrap gap-2">
      <Input className="min-w-56 flex-1" placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)} aria-label={placeholder} />
      <div className="relative w-44">
        <span className="pointer-events-none absolute left-2.5 top-2 text-sm text-ink-3">R$ ≥</span>
        <Input className="tabular pl-11" inputMode="decimal" placeholder="valor mínimo" value={minimo} onChange={(e) => setMinimo(e.target.value)} aria-label="Valor mínimo em reais" />
      </div>
      {children}
    </div>
  )
}

function Resumo({ n, total, onCsv }: { n: number; total: number; onCsv: () => void }) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-sm">
      <p className="text-ink-2">
        <span className="tabular font-semibold text-ink">{int(n)}</span> registros · soma <span className="tabular font-semibold text-ink">{brl(total)}</span>
      </p>
      <Button variant="outline" size="sm" onClick={onCsv} disabled={!n}>
        <Download className="h-4 w-4" aria-hidden /> Baixar CSV filtrado
      </Button>
    </div>
  )
}
