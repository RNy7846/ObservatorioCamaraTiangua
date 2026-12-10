import { useMemo } from 'react'
import { ExternalLink as ExtIcon } from 'lucide-react'
import type { Contract, Expense } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { brl, dateBR, int, normalize } from '@/lib/format'
import { Badge, Card, CardContent, ExternalLink, Sheet, SheetContent } from '@/components/ui'
import { LoadState, Stat } from '@/components/common'

type ExpensesFile = { items: Expense[] }
type ContractsFile = { items: Contract[] }

const chave = (s: string) => normalize(s).replace(/[^a-z0-9]/g, '')

/** Drawer do fornecedor (?fornecedor=NOME): pagamentos, contratos e links oficiais. */
export function SupplierDrawer() {
  const { value, close } = useDrawerParam('fornecedor')
  return (
    <Sheet open={!!value} onOpenChange={(o) => !o && close()}>
      {value && (
        <SheetContent title={value} description="Pagamentos e contratos com a Câmara Municipal de Tianguá">
          <SupplierBody nome={value} />
        </SheetContent>
      )}
    </Sheet>
  )
}

function SupplierBody({ nome }: { nome: string }) {
  const ex = useJson<ExpensesFile>('expenses.json')
  const ct = useJson<ContractsFile>('contracts.json')
  const k = chave(nome)

  const dados = useMemo(() => {
    const itens = (ex.data?.items ?? []).filter((e) => chave(e.credor) === k)
    const pagamentos = itens.filter((e) => e.etapa === 'pagamento').sort((a, b) => b.data.localeCompare(a.data))
    const empenhado = itens.filter((e) => e.etapa === 'empenho').reduce((s, e) => s + e.valor, 0)
    const pago = pagamentos.reduce((s, e) => s + e.valor, 0)
    const porAno = new Map<number, number>()
    for (const p of pagamentos) porAno.set(p.ano, (porAno.get(p.ano) ?? 0) + p.valor)
    const documento = itens.find((e) => e.documento)?.documento ?? null
    const categorias = [...new Set(itens.map((e) => e.categoria))]
    return { pagamentos, empenhado, pago, porAno: [...porAno].sort((a, b) => b[0] - a[0]), documento, categorias }
  }, [ex.data, k])

  const contratos = useMemo(
    () => (ct.data?.items ?? []).filter((c) => chave(c.fornecedor) === k || (dados.documento && c.documento === dados.documento)),
    [ct.data, k, dados.documento],
  )

  return (
    <LoadState loading={ex.loading || ct.loading} error={ex.error || ct.error}>
      <div className="space-y-6">
        <div className="flex flex-wrap gap-2 text-sm text-ink-2">
          {dados.documento && <span className="tabular">CPF/CNPJ conforme publicado: {dados.documento}</span>}
          {dados.categorias.map((c) => <Badge key={c} variant="outline">{c}</Badge>)}
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Stat label="Total pago (período coberto)" value={brl(dados.pago)} />
          <Stat label="Total empenhado" value={brl(dados.empenhado)} />
          <Stat label="Pagamentos" value={int(dados.pagamentos.length)} />
        </div>
        {dados.porAno.length > 0 && (
          <div>
            <h4 className="mb-2 text-sm font-semibold">Pago por ano</h4>
            <ul className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
              {dados.porAno.map(([a, v]) => (
                <li key={a}><span className="text-ink-3">{a}:</span> <span className="tabular font-medium">{brl(v)}</span></li>
              ))}
            </ul>
          </div>
        )}

        <div>
          <h4 className="mb-2 text-sm font-semibold">Contratos ({contratos.length})</h4>
          {contratos.length === 0 ? (
            <p className="text-sm text-ink-2">Nenhum contrato publicado com este fornecedor no período coletado.</p>
          ) : (
            <div className="space-y-2">
              {contratos.map((c) => (
                <Card key={c.id}>
                  <CardContent className="p-3 sm:p-3">
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-semibold">Contrato {c.numero}</span>
                      {c.vigente ? <Badge variant="ok">Vigente</Badge> : <Badge variant="outline">Encerrado</Badge>}
                      <span className="tabular text-ink-3">{dateBR(c.vigencia_inicio)} → {dateBR(c.vigencia_fim)}</span>
                    </div>
                    <p className="mt-1 text-sm">{c.objeto}</p>
                    <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-sm">
                      <span className="tabular font-medium">{brl(c.valor_atualizado || c.valor_original)}</span>
                      <ExternalLink href={c.url} className="inline-flex items-center gap-1 text-sm">
                        {c.url_tipo === 'detalhe' ? 'Ver contrato oficial' : 'Ver na consulta oficial'} <ExtIcon className="h-3.5 w-3.5" aria-hidden />
                      </ExternalLink>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>

        <div>
          <h4 className="mb-2 text-sm font-semibold">Pagamentos ({dados.pagamentos.length})</h4>
          <div className="overflow-x-auto rounded-lg border border-rule">
            <table className="w-full text-sm">
              <thead className="bg-surface-2 text-left text-xs text-ink-2">
                <tr>
                  <th className="px-3 py-2 font-medium">Data</th>
                  <th className="px-3 py-2 font-medium">Objeto</th>
                  <th className="px-3 py-2 text-right font-medium">Valor</th>
                  <th className="px-3 py-2 font-medium"><span className="sr-only">Fonte</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {dados.pagamentos.slice(0, 200).map((p) => (
                  <tr key={p.id} className="align-top">
                    <td className="tabular whitespace-nowrap px-3 py-2">{dateBR(p.data)}</td>
                    <td className="px-3 py-2">{p.objeto || p.elemento}</td>
                    <td className="tabular whitespace-nowrap px-3 py-2 text-right">{brl(p.valor)}</td>
                    <td className="px-3 py-2">
                      <ExternalLink href={p.url_fonte} className="text-xs">Fonte</ExternalLink>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {dados.pagamentos.length > 200 && <p className="mt-2 text-xs text-ink-3">Exibindo os 200 mais recentes. Use o Explorador de Dados para a lista completa.</p>}
        </div>
      </div>
    </LoadState>
  )
}
