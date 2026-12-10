import { useEffect } from 'react'
import { Moon, Sun, ShieldCheck, ShieldAlert, ShieldX, BookOpen } from 'lucide-react'
import { useJson } from '@/lib/data'
import type { Metadata, Summary } from '@/lib/types'
import { useAppState } from '@/lib/app-state'
import { dateTimeBR } from '@/lib/format'
import { Badge, Button, Dialog, DialogContent, DialogTrigger, NativeSelect, Popover, PopoverContent, PopoverTrigger } from '@/components/ui'
import { Methodology } from '@/components/Methodology'
import { InstallButton } from '@/components/InstallPrompt'

const ROTULO_FONTE: Record<string, string> = {
  despesas: 'Despesas (empenho/liquidação/pagamento)',
  contratos: 'Contratos',
  leis: 'Coletânea de Leis',
  vereadores: 'Parlamentares e perfis',
  proposicoes: 'Proposições',
  diarias: 'Diárias',
  sessoes: 'Sessões, presença e votos',
  tce: 'Conferência TCE-CE',
}

export function StatusBar() {
  const meta = useJson<Metadata>('metadata.json')
  const summary = useJson<Summary>('summary.json')
  const { theme, toggleTheme, ano, setAno } = useAppState()
  const anos = summary.data?.financeiro.anos ?? []

  useEffect(() => {
    if (summary.data && ano == null) setAno(summary.data.financeiro.ano_padrao)
  }, [summary.data, ano, setAno])

  const m = meta.data
  const status = m?.status_geral
  const Icon = status === 'ok' ? ShieldCheck : status === 'parcial' ? ShieldAlert : ShieldX
  const variant = status === 'ok' ? 'ok' : status === 'parcial' ? 'warn' : 'error'
  const rotulo = status === 'ok' ? 'Fontes íntegras' : status === 'parcial' ? 'Fontes parciais' : 'Falha nas fontes'

  return (
    <div className="sticky top-0 z-30 border-b border-rule bg-surface/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2 text-sm sm:px-6">
        <span className="text-ink-2">
          Última sincronização automática:{' '}
          <strong className="tabular text-ink">{m ? dateTimeBR(m.ultima_atualizacao) : '…'}</strong>
        </span>
        {m && (
          <Popover>
            <PopoverTrigger asChild>
              <button className="cursor-pointer" aria-label="Ver integridade das fontes">
                <Badge variant={variant}>
                  <Icon className="h-3.5 w-3.5" aria-hidden />
                  {rotulo}
                </Badge>
              </button>
            </PopoverTrigger>
            <PopoverContent className="w-96">
              <p className="mb-2 font-semibold">Integridade por fonte</p>
              <ul className="space-y-1.5">
                {Object.entries(m.fontes).map(([k, f]) => (
                  <li key={k} className="flex items-start justify-between gap-3">
                    <span>
                      {ROTULO_FONTE[k] ?? k}
                      {f.mensagens.length > 0 && <span className="block text-xs text-ink-3">{f.mensagens[0]}</span>}
                    </span>
                    <Badge variant={f.status === 'ok' ? 'ok' : f.status === 'parcial' ? 'warn' : f.status === 'erro' ? 'error' : 'outline'}>
                      {f.status === 'ok' ? 'ok' : f.status === 'parcial' ? 'parcial' : f.status === 'erro' ? 'erro' : 'não executado'}
                      {f.registros ? ` · ${f.registros.toLocaleString('pt-BR')}` : ''}
                    </Badge>
                  </li>
                ))}
              </ul>
              {m.conectividade?.alerta && <p className="mt-3 text-xs text-ink-2">⚠ {m.conectividade.alerta}</p>}
              <p className="mt-3 text-xs text-ink-3">
                Se uma fonte falha, o último retrato válido é mantido — nunca substituímos dados bons por arquivos vazios.
              </p>
            </PopoverContent>
          </Popover>
        )}
        <div className="ml-auto flex items-center gap-2">
          <label className="flex items-center gap-1.5 text-ink-2">
            <span className="hidden sm:inline">Exercício</span>
            <NativeSelect
              aria-label="Ano do exercício"
              value={ano ?? ''}
              onChange={(e) => setAno(Number(e.target.value))}
              className="tabular h-8"
            >
              {anos.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </NativeSelect>
          </label>
          <Dialog>
            <DialogTrigger asChild>
              <Button variant="outline" size="sm">
                <BookOpen className="h-4 w-4" aria-hidden /> Metodologia e Fontes
              </Button>
            </DialogTrigger>
            <DialogContent title="Metodologia e Fontes">
              <Methodology meta={m} />
            </DialogContent>
          </Dialog>
          <InstallButton />
          <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema escuro'}>
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </Button>
        </div>
      </div>
    </div>
  )
}
