import { useDeferredValue, useMemo, useState } from 'react'
import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table'
import { ArrowDownUp, Download } from 'lucide-react'
import type { Contract, Expense } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { brl, dateBR, download, int, normalize, toCSV } from '@/lib/format'
import { Badge, Button, Card, CardContent, Input, NativeSelect, Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui'
import { LoadState, SectionHeader } from '@/components/common'
import { CATEGORIAS } from '@/sections/MoneySection'

const decimalBR = (v: number) => v.toFixed(2).replace('.', ',')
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
        </TabsList>
        <TabsContent value="despesas" className="pt-4">
          <Despesas />
        </TabsContent>
        <TabsContent value="contratos" className="pt-4">
          <Contratos />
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

function DataTable<T>({ data, columns, sortInicial }: { data: T[]; columns: ColumnDef<T>[]; sortInicial: SortingState }) {
  const [sorting, setSorting] = useState<SortingState>(sortInicial)
  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    autoResetPageIndex: true,
    initialState: { pagination: { pageSize: 25 } },
  })
  const { pageIndex, pageSize } = table.getState().pagination
  return (
    <Card>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-surface-2 text-left text-xs text-ink-2">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => {
                  const right = (h.column.columnDef.meta as { right?: boolean } | undefined)?.right
                  return (
                    <th key={h.id} className={`px-3 py-2 font-medium ${right ? 'text-right' : ''}`}>
                      {h.column.getCanSort() ? (
                        <button className="inline-flex cursor-pointer items-center gap-1 hover:text-ink" onClick={h.column.getToggleSortingHandler()}>
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          <ArrowDownUp className="h-3 w-3" aria-hidden />
                          <span className="sr-only">ordenar</span>
                          {h.column.getIsSorted() === 'asc' ? '↑' : h.column.getIsSorted() === 'desc' ? '↓' : ''}
                        </button>
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-rule">
            {table.getRowModel().rows.map((r) => (
              <tr key={r.id} className="align-top hover:bg-surface-2/60">
                {r.getVisibleCells().map((c) => {
                  const right = (c.column.columnDef.meta as { right?: boolean } | undefined)?.right
                  return (
                    <td key={c.id} className={`px-3 py-2 ${right ? 'text-right' : ''}`}>
                      {flexRender(c.column.columnDef.cell, c.getContext())}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CardContent className="flex flex-wrap items-center justify-between gap-2 border-t border-rule py-3 sm:py-3">
        <p className="tabular text-xs text-ink-2">
          {data.length ? `${int(pageIndex * pageSize + 1)}–${int(Math.min((pageIndex + 1) * pageSize, data.length))} de ${int(data.length)}` : 'Nenhum registro'}
        </p>
        <div className="flex items-center gap-2">
          <NativeSelect aria-label="Linhas por página" value={pageSize} onChange={(e) => table.setPageSize(Number(e.target.value))}>
            {[25, 50, 100].map((n) => <option key={n} value={n}>{n} por página</option>)}
          </NativeSelect>
          <Button variant="outline" size="sm" onClick={() => table.previousPage()} disabled={!table.getCanPreviousPage()}>Anterior</Button>
          <Button variant="outline" size="sm" onClick={() => table.nextPage()} disabled={!table.getCanNextPage()}>Próxima</Button>
        </div>
      </CardContent>
    </Card>
  )
}
