/* Tabela ordenável e paginada (TanStack Table v8) usada no Explorador e nas páginas do Ceará. */
import { useState } from 'react'
import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table'
import { ArrowDownUp } from 'lucide-react'
import { int } from '@/lib/format'
import { Button, Card, CardContent, NativeSelect } from '@/components/ui'

export function DataTable<T>({ data, columns, sortInicial, pageSize: tamanhoInicial = 25 }: { data: T[]; columns: ColumnDef<T>[]; sortInicial: SortingState; pageSize?: number }) {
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
    initialState: { pagination: { pageSize: tamanhoInicial } },
  })
  const { pageIndex, pageSize } = table.getState().pagination
  return (
    <Card>
      <div className="relative overflow-x-auto">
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
