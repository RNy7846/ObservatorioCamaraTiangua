import { useMemo, useState } from 'react'
import * as PopoverPrimitive from '@radix-ui/react-popover'
import { ChevronDown, FileText, ShieldCheck } from 'lucide-react'
import type { CouncilorsFile, EstadoPresenca, Presenca, Recorte, Sessao, SessionsFile, Votacao, Voto } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { cn, dateBR, int, ROTULO_LEITURA, ROTULO_PRESENCA, ROTULO_RECORTE, ROTULO_VOTO } from '@/lib/format'
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, ExternalLink, PopoverContent, Segmented } from '@/components/ui'
import { Legend, LoadState, SectionHeader, StackBar } from '@/components/common'
import { VOTO_COR } from '@/components/CouncilorDrawer'

const ESTADO_VIS: Record<EstadoPresenca | 'sem_dados', { cor: string; glyph: string; hatch?: boolean; rotulo: string }> = {
  presente: { cor: 'var(--pres-presente)', glyph: '', rotulo: ROTULO_PRESENCA.presente },
  ausencia_justificada: { cor: 'var(--pres-just)', glyph: 'J', hatch: true, rotulo: ROTULO_PRESENCA.ausencia_justificada },
  ausencia_nao_justificada: { cor: 'var(--pres-nj)', glyph: '×', rotulo: ROTULO_PRESENCA.ausencia_nao_justificada },
  nao_consta: { cor: 'var(--pres-sem)', glyph: '–', rotulo: 'Não consta / afastado' },
  sem_dados: { cor: 'var(--pres-sem)', glyph: '?', hatch: true, rotulo: 'Sessão sem dados verificáveis' },
}

export function PlenarioPage() {
  const sf = useJson<SessionsFile>('sessions.json')
  const cf = useJson<CouncilorsFile>('councilors.json')
  const [recorte, setRecorte] = useState<Recorte>('ano_atual')
  const inicio = cf.data?.recortes[recorte] ?? '0000'
  const sessoes = useMemo(
    () => (sf.data?.sessoes ?? []).filter((s) => s.data >= inicio).sort((a, b) => a.data.localeCompare(b.data)),
    [sf.data, inicio],
  )
  const cob = sf.data?.cobertura[recorte]

  return (
    <>
      <SectionHeader kicker="Plenário" title="Sessões, presença e votações">
        Presença e votos extraídos do painel eletrônico oficial da Câmara e das atas publicadas. Cada célula e cada voto
        leva ao trecho oficial e ao documento de origem.
      </SectionHeader>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Segmented
          label="Período"
          value={recorte}
          onChange={setRecorte}
          options={(['90d', 'ano_atual', 'mandato'] as Recorte[]).map((r) => ({ value: r, label: ROTULO_RECORTE[r] }))}
        />
      </div>
      <LoadState loading={sf.loading || cf.loading} error={sf.error || cf.error} h="h-96">
        {cob && (
          <div className="mb-6 grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-1">
              <CardContent className="flex gap-3">
                <ShieldCheck className="mt-0.5 h-6 w-6 shrink-0 text-good-text" aria-hidden />
                <div>
                  <p className="font-semibold">
                    Dados extraídos de <span className="tabular">{int(cob.verificaveis)}</span> de <span className="tabular">{int(cob.total)}</span> sessões com ata ou painel legível
                  </p>
                  <ul className="mt-2 space-y-0.5 text-xs text-ink-2">
                    {Object.entries(cob.por_status_leitura).map(([k, n]) => (
                      <li key={k}>{ROTULO_LEITURA[k] ?? k}: <span className="tabular">{int(n)}</span></li>
                    ))}
                  </ul>
                  <p className="mt-2 text-xs text-ink-2">
                    <span className="tabular">{int(cob.votacoes)}</span> votações ({int(cob.votacoes_nominais)} nominais, {int(cob.votacoes_simbolicas)} simbólicas);{' '}
                    <span className="tabular">{int(cob.votacoes_com_divergencia)}</span> com voto contrário ou abstenção.
                  </p>
                </div>
              </CardContent>
            </Card>
            <Card className="lg:col-span-2">
              <CardContent className="space-y-2 text-sm text-ink-2">
                <p className="font-semibold text-ink">Como ler: votação nominal × simbólica</p>
                <p>
                  <strong className="text-ink">Nominal:</strong> cada vereador registra seu voto no painel eletrônico; o voto individual é publicado e aparece aqui como
                  “voto nominal explícito”. O presidente da sessão, em regra, não vota (aparece como “Presidência”).
                </p>
                <p>
                  <strong className="text-ink">Simbólica:</strong> o presidente pede que quem concorda permaneça como está; só o resultado é registrado. Não inventamos votos
                  individuais: só atribuímos “sim” quando a ata diz literalmente “por unanimidade” e a presença na sessão é verificada — esses votos são marcados
                  como “derivados de unanimidade em ata”. “Aprovado por maioria” não gera votos individuais.
                </p>
                <p>
                  <strong className="text-ink">Presença:</strong> ata escaneada sem texto ou não publicada nunca vira falta — a sessão fica marcada “sem dados
                  verificáveis” e sai do cálculo.
                </p>
              </CardContent>
            </Card>
          </div>
        )}
        {cf.data && <Heatmap sessoes={sessoes} vereadores={cf.data.vereadores.map((v) => ({ id: v.id, nome: v.nome_parlamentar }))} />}
        <VotosFeed sessoes={sessoes} />
      </LoadState>
    </>
  )
}

type Sel = { s: Sessao; p: Presenca | null; nome: string; el: HTMLElement }

function Heatmap({ sessoes, vereadores }: { sessoes: Sessao[]; vereadores: { id: number; nome: string }[] }) {
  const [sel, setSel] = useState<Sel | null>(null)
  const { open: abrirVereador } = useDrawerParam('vereador')
  const nomes = [...vereadores].sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'))
  const idx = useMemo(() => {
    const m = new Map<string, Presenca>()
    for (const s of sessoes) for (const p of s.presenca) if (p.vereador_id != null) m.set(`${s.id}:${p.vereador_id}`, p)
    return m
  }, [sessoes])

  return (
    <Card>
      <CardHeader>
        <CardTitle>Mapa de presença</CardTitle>
        <CardDescription>Vereadores × sessões (ordem cronológica). Clique em uma célula para ver o registro oficial.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <Legend items={(Object.keys(ESTADO_VIS) as (keyof typeof ESTADO_VIS)[]).map((k) => ({ label: ESTADO_VIS[k].rotulo, color: ESTADO_VIS[k].cor, hatch: ESTADO_VIS[k].hatch, glyph: ESTADO_VIS[k].glyph }))} />
        {sessoes.length === 0 ? (
          <p className="text-sm text-ink-2">Nenhuma sessão no período.</p>
        ) : (
          <div className="overflow-x-auto pb-2">
            <table className="border-separate border-spacing-[2px] text-xs">
              <thead>
                <tr>
                  <th className="sticky left-0 z-10 bg-surface" />
                  {sessoes.map((s) => (
                    <th key={s.id} className="h-14 w-4 align-bottom font-normal text-ink-3">
                      <span className="tabular inline-block origin-bottom-left translate-x-2 -rotate-60 whitespace-nowrap text-[10px]">{dateBR(s.data).slice(0, 5)}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {nomes.map((v) => (
                  <tr key={v.id}>
                    <th scope="row" className="sticky left-0 z-10 bg-surface pr-2 text-left font-medium whitespace-nowrap">
                      <button className="cursor-pointer hover:underline" onClick={() => abrirVereador(String(v.id))}>{v.nome}</button>
                    </th>
                    {sessoes.map((s) => {
                      const p = idx.get(`${s.id}:${v.id}`) ?? null
                      const k: keyof typeof ESTADO_VIS = s.sem_dados_verificaveis ? 'sem_dados' : p ? p.estado : 'nao_consta'
                      const vis = ESTADO_VIS[k]
                      return (
                        <td key={s.id} className="p-0">
                          <button
                            aria-label={`${v.nome}, ${dateBR(s.data)}: ${vis.rotulo}`}
                            onClick={(e) => setSel({ s, p, nome: v.nome, el: e.currentTarget })}
                            className={cn(
                              'swatch flex h-4 w-4 cursor-pointer items-center justify-center rounded-[3px] text-[10px] font-bold leading-none text-white hover:outline-2 hover:outline-ink',
                              vis.hatch && 'hatch',
                              k === 'nao_consta' || k === 'sem_dados' ? 'text-ink-2' : '',
                            )}
                            style={{ background: vis.cor }}
                          >
                            {vis.glyph}
                          </button>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <PopoverPrimitive.Root open={!!sel} onOpenChange={(o) => !o && setSel(null)}>
          {sel && <PopoverPrimitive.Anchor virtualRef={{ current: sel.el }} />}
          {sel && (
            <PopoverContent>
              <p className="font-semibold">{sel.nome}</p>
              <p className="text-ink-2">{sel.s.titulo} · <span className="tabular">{dateBR(sel.s.data)}</span></p>
              {sel.s.sem_dados_verificaveis ? (
                <p className="mt-2">
                  Sessão sem dados verificáveis ({sel.s.alerta_qualidade ?? ROTULO_LEITURA[sel.s.status_leitura]}). Não é contada como presença nem como falta.
                </p>
              ) : sel.p ? (
                <>
                  <p className="mt-2 font-medium">{ROTULO_PRESENCA[sel.p.estado]}</p>
                  {sel.p.motivo_justificativa && <p>Justificativa: {sel.p.motivo_justificativa}</p>}
                  {sel.p.inconsistencia && <p className="mt-1 text-xs">{sel.p.inconsistencia}. Não contado como falta.</p>}
                  <blockquote className="mt-2 border-l-2 border-rule pl-2 text-xs text-ink-2">
                    “{sel.p.trecho_oficial.texto}”
                    {sel.p.trecho_oficial.pagina ? ` (p. ${sel.p.trecho_oficial.pagina})` : ''}
                  </blockquote>
                </>
              ) : (
                <p className="mt-2">Nome não consta no registro desta sessão.</p>
              )}
              <div className="mt-2 flex flex-wrap gap-3 text-xs">
                <ExternalLink href={sel.s.url_presenca}>Painel de presença</ExternalLink>
                {sel.s.url_ata_pdf ? <ExternalLink href={sel.s.url_ata_pdf}>Abrir ata oficial</ExternalLink> : <ExternalLink href={sel.s.url_ata}>Página da ata</ExternalLink>}
              </div>
            </PopoverContent>
          )}
        </PopoverPrimitive.Root>
      </CardContent>
    </Card>
  )
}

const ORDEM_VOTO: Voto[] = ['sim', 'nao', 'abstencao', 'ausente', 'nao_votou', 'nao_votou_presidencia']

function temDivergencia(v: Votacao) {
  return v.houve_divergencia || v.votos.some((x) => x.voto === 'nao' || x.voto === 'abstencao')
}

function VotosFeed({ sessoes }: { sessoes: Sessao[] }) {
  const [soDiv, setSoDiv] = useState(false)
  const [limite, setLimite] = useState(25)
  const itens = useMemo(() => {
    const out: { s: Sessao; v: Votacao }[] = []
    for (const s of sessoes) for (const v of s.votacoes) out.push({ s, v })
    out.sort((a, b) => b.s.data.localeCompare(a.s.data))
    return soDiv ? out.filter((x) => temDivergencia(x.v)) : out
  }, [sessoes, soDiv])

  return (
    <Card className="mt-6">
      <CardHeader className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <CardTitle>Votações</CardTitle>
          <CardDescription><span className="tabular">{int(itens.length)}</span> votações no período</CardDescription>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={soDiv} onChange={(e) => setSoDiv(e.target.checked)} className="h-4 w-4 accent-[var(--accent)]" />
          Mostrar apenas votações com voto contrário ou abstenção
        </label>
      </CardHeader>
      <CardContent className="space-y-3">
        <Legend items={(['sim', 'nao', 'abstencao', 'ausente'] as Voto[]).map((k) => ({ label: ROTULO_VOTO[k], color: VOTO_COR[k], hatch: k === 'abstencao' }))} />
        <ul className="divide-y divide-rule">
          {itens.slice(0, limite).map(({ s, v }) => <VotacaoItem key={`${s.id}-${v.id}`} s={s} v={v} />)}
        </ul>
        {itens.length > limite && (
          <button className="w-full cursor-pointer rounded-md border border-rule py-2 text-sm hover:bg-surface-2" onClick={() => setLimite((l) => l + 50)}>
            Mostrar mais ({int(itens.length - limite)})
          </button>
        )}
        {itens.length === 0 && <p className="text-sm text-ink-2">Nenhuma votação no período{soDiv ? ' com voto contrário ou abstenção' : ''}.</p>}
      </CardContent>
    </Card>
  )
}

function VotacaoItem({ s, v }: { s: Sessao; v: Votacao }) {
  const pl = v.placar
  const grupos = useMemo(() => {
    const m = new Map<Voto, string[]>()
    for (const x of v.votos) m.set(x.voto, [...(m.get(x.voto) ?? []), x.nome])
    return ORDEM_VOTO.filter((k) => m.has(k)).map((k) => [k, m.get(k)!] as const)
  }, [v.votos])
  const derivado = v.votos.some((x) => x.origem_voto === 'unanimidade_em_ata')
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="tabular text-ink-3">{dateBR(s.data)}</span>
        <span className="font-semibold">{v.materia}</span>
        <Badge variant={v.tipo_votacao === 'nominal' ? 'default' : 'outline'}>{v.tipo_votacao === 'nominal' ? 'Nominal' : v.tipo_votacao === 'simbolica' ? 'Simbólica' : 'Tipo não informado'}</Badge>
        <Badge variant={v.resultado === 'aprovado' ? 'ok' : v.resultado === 'rejeitado' ? 'error' : 'outline'}>{v.resultado.replace('_', ' ')}</Badge>
        {v.unanime && <Badge variant="outline">Unânime</Badge>}
        {derivado && <Badge variant="warn">Votos derivados de “por unanimidade” na ata</Badge>}
      </div>
      <p className="mt-1 text-sm">{v.ementa}</p>
      {v.autor && <p className="text-xs text-ink-3">Autor: {v.autor}</p>}
      {pl && (
        <div className="mt-2 max-w-xl">
          <StackBar
            height={10}
            label={`Placar: ${pl.sim} sim, ${pl.nao} não, ${pl.abstencao} abstenções`}
            parts={[
              { label: 'Sim', value: pl.sim, color: VOTO_COR.sim },
              { label: 'Não', value: pl.nao, color: VOTO_COR.nao },
              { label: 'Abstenção', value: pl.abstencao, color: VOTO_COR.abstencao, hatch: true },
              { label: 'Ausente/não votou', value: (pl.ausente ?? 0) + (pl.nao_votou ?? 0), color: VOTO_COR.ausente },
            ]}
          />
          <p className="tabular mt-1 text-xs text-ink-2">
            {pl.sim} sim · {pl.nao} não · {pl.abstencao} abstenção{pl.ausente ? ` · ${pl.ausente} ausente` : ''}
          </p>
        </div>
      )}
      <details className="group mt-2">
        <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-sm text-accent">
          <ChevronDown className="h-4 w-4 transition-transform group-open:rotate-180" aria-hidden /> Votos individuais e fonte
        </summary>
        <div className="mt-2 space-y-3 rounded-md bg-surface-2 p-3 text-sm">
          {grupos.length ? (
            grupos.map(([k, nomes]) => (
              <div key={k}>
                <p className="flex items-center gap-1.5 font-medium">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: VOTO_COR[k] }} />
                  {ROTULO_VOTO[k]} ({nomes.length})
                </p>
                <p className="text-ink-2">{nomes.join(', ')}</p>
              </div>
            ))
          ) : (
            <p className="text-ink-2">Votação simbólica sem votos individuais publicados.</p>
          )}
          {v.trecho_oficial?.texto && (
            <blockquote className="border-l-2 border-rule pl-2 text-xs text-ink-2">
              “{v.trecho_oficial.texto}”{v.trecho_oficial.pagina ? ` (ata, p. ${v.trecho_oficial.pagina})` : ''}
            </blockquote>
          )}
          <div className="flex flex-wrap gap-3 text-xs">
            <a href={v.url_resultados} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">
              <FileText className="h-3 w-3" aria-hidden /> Resultado no painel oficial
            </a>
            {v.url_ata_pdf && <ExternalLink href={v.url_ata_pdf}>Ata oficial (PDF)</ExternalLink>}
          </div>
        </div>
      </details>
    </li>
  )
}
