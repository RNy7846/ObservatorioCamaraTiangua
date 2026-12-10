import { useCallback, useMemo, useState } from 'react'
import { FileText } from 'lucide-react'
import type { Atividade, Councilor, CouncilorsFile, Recorte, UltimoVoto } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { brl, dateBR, int, pct, ROTULO_RECORTE, ROTULO_VOTO } from '@/lib/format'
import { Badge, ExternalLink, NativeSelect, Segmented, Sheet, SheetContent, Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui'
import { EChart, baseOption, type Tokens } from '@/components/charts/EChart'
import { Legend, LoadState, StackBar, Stat } from '@/components/common'

export const TIPOS_ROTULO: Record<string, string> = {
  PLO: 'Projetos de lei',
  PDL: 'Decretos legislativos',
  Requerimento: 'Requerimentos',
  Indicacao: 'Indicações',
  Mocao: 'Moções',
  Outros: 'Outros',
}
export const TIPOS_ORDEM = ['PLO', 'PDL', 'Requerimento', 'Indicacao', 'Mocao', 'Outros'] as const

export const VOTO_COR: Record<string, string> = {
  sim: 'var(--voto-sim)',
  nao: 'var(--voto-nao)',
  abstencao: 'var(--voto-abst)',
  ausente: 'var(--voto-aus)',
  nao_votou: 'var(--voto-aus)',
  nao_votou_presidencia: 'var(--voto-aus)',
}

export function CouncilorDrawer() {
  const { value, close } = useDrawerParam('vereador')
  const f = useJson<CouncilorsFile>('councilors.json')
  const v = f.data?.vereadores.find((x) => String(x.id) === value)
  return (
    <Sheet open={!!value} onOpenChange={(o) => !o && close()}>
      {value && (
        <SheetContent
          title={v ? v.nome_parlamentar : 'Vereador'}
          description={v ? [v.partido, v.cargo_mesa, v.nome_civil && `Nome civil: ${v.nome_civil}`].filter(Boolean).join(' · ') : undefined}
        >
          <LoadState loading={f.loading} error={f.error}>
            {v ? <CouncilorBody v={v} /> : <p className="text-ink-2">Vereador não encontrado na legislatura atual.</p>}
          </LoadState>
        </SheetContent>
      )}
    </Sheet>
  )
}

function CouncilorBody({ v }: { v: Councilor }) {
  const [recorte, setRecorte] = useState<Recorte>('mandato')
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          {v.foto && <img src={v.foto} alt="" className="h-14 w-14 rounded-full border border-rule object-cover" loading="lazy" />}
          <div className="text-sm">
            <ExternalLink href={v.url_perfil}>Perfil oficial na Câmara</ExternalLink>
            {v.email && <p className="text-ink-3">{v.email}</p>}
          </div>
        </div>
        <Segmented
          label="Período"
          value={recorte}
          onChange={setRecorte}
          options={(['90d', 'ano_atual', 'mandato'] as Recorte[]).map((r) => ({ value: r, label: ROTULO_RECORTE[r] }))}
        />
      </div>
      <Tabs defaultValue="atuacao">
        <TabsList>
          <TabsTrigger value="atuacao">Atuação legislativa</TabsTrigger>
          <TabsTrigger value="plenario">Presença e Votos</TabsTrigger>
          {v.diarias && <TabsTrigger value="diarias">Diárias</TabsTrigger>}
        </TabsList>
        <TabsContent value="atuacao" className="pt-4">
          <Atuacao v={v} recorte={recorte} />
        </TabsContent>
        <TabsContent value="plenario" className="pt-4">
          <PresencaVotos v={v} recorte={recorte} />
        </TabsContent>
        {v.diarias && (
          <TabsContent value="diarias" className="pt-4">
            <Diarias v={v} recorte={recorte} />
          </TabsContent>
        )}
      </Tabs>
    </div>
  )
}

function Atuacao({ v, recorte }: { v: Councilor; recorte: Recorte }) {
  const r = v.recortes?.[recorte]
  const [tipo, setTipo] = useState('')
  const [impacto, setImpacto] = useState('')
  const [limite, setLimite] = useState(25)

  const doPeriodo = useMemo(() => v.proposicoes.filter((p) => !r || (p.data ?? '') >= r.inicio), [v.proposicoes, r])
  const temas = useMemo(() => {
    const m = new Map<string, number>()
    for (const p of doPeriodo) m.set(p.tema, (m.get(p.tema) ?? 0) + 1)
    return [...m].sort((a, b) => b[1] - a[1]).slice(0, 8)
  }, [doPeriodo])
  const timeline = doPeriodo.filter((p) => (!tipo || grupo(p) === tipo) && (!impacto || p.impacto === impacto))

  const buildTemas = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      grid: { left: 4, right: 36, top: 4, bottom: 4, containLabel: true },
      xAxis: { type: 'value', show: false },
      yAxis: { type: 'category', inverse: true, data: temas.map((x) => x[0]), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: t.ink2, fontSize: 11 } },
      series: [
        {
          type: 'bar',
          name: 'Proposições',
          barMaxWidth: 14,
          data: temas.map((x) => ({ value: x[1], itemStyle: { color: x[0] === 'Homenagens e Títulos' ? t.simbolica : t.substantiva, borderRadius: [0, 4, 4, 0] } })),
          label: { show: true, position: 'right', color: t.ink2, fontSize: 11 },
        },
      ],
    }),
    [temas],
  )

  if (!r) return <p className="text-ink-2">Sem proposições vinculadas a este vereador.</p>
  const svs = r.substantivas_vs_simbolicas
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label="Proposições" value={int(r.total_proposicoes)} sub={`desde ${dateBR(r.inicio)}`} />
        <Stat label="Projetos de lei substantivos" value={int(r.plo_substantivos)} />
        <Stat label="Políticas públicas" value={pct(svs.pct_substantivas)} sub={`${int(svs.substantivas)} proposições`} />
        <Stat label="Perfil no período" value={<span className="text-sm font-medium leading-snug">{r.tipo_predominante}</span>} />
      </div>
      <div>
        <h4 className="mb-2 text-sm font-semibold">Distribuição por tipo</h4>
        <ul className="space-y-1.5 text-sm">
          {TIPOS_ORDEM.filter((k) => r.por_tipo[k]).map((k) => (
            <li key={k} className="grid grid-cols-[9rem_1fr_3rem] items-center gap-2">
              <span className="text-ink-2">{TIPOS_ROTULO[k]}</span>
              <div className="h-2.5 rounded-full bg-surface-2">
                <div className="h-full rounded-full" style={{ width: `${(r.por_tipo[k] / r.total_proposicoes) * 100}%`, background: 'var(--accent)' }} />
              </div>
              <span className="tabular text-right">{int(r.por_tipo[k])}</span>
            </li>
          ))}
        </ul>
      </div>
      {temas.length > 0 && (
        <div>
          <h4 className="mb-1 text-sm font-semibold">Temas mais frequentes</h4>
          <EChart ariaLabel="Proposições por tema" height={Math.max(120, temas.length * 28)} build={buildTemas} />
        </div>
      )}
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-semibold">Histórico completo ({int(timeline.length)})</h4>
          <div className="flex gap-2">
            <NativeSelect aria-label="Filtrar por tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}>
              <option value="">Todos os tipos</option>
              {TIPOS_ORDEM.map((k) => <option key={k} value={k}>{TIPOS_ROTULO[k]}</option>)}
            </NativeSelect>
            <NativeSelect aria-label="Filtrar por impacto" value={impacto} onChange={(e) => setImpacto(e.target.value)}>
              <option value="">Todo impacto</option>
              <option value="substantiva">Políticas públicas</option>
              <option value="simbolica">Simbólicas</option>
            </NativeSelect>
          </div>
        </div>
        <ol className="relative space-y-3 border-l border-rule pl-4">
          {timeline.slice(0, limite).map((p) => <TimelineItem key={p.id} p={p} />)}
        </ol>
        {timeline.length > limite && (
          <button className="mt-3 cursor-pointer text-sm text-accent hover:underline" onClick={() => setLimite((l) => l + 50)}>
            Mostrar mais ({int(timeline.length - limite)})
          </button>
        )}
      </div>
    </div>
  )
}

function grupo(p: Atividade): string {
  const s = p.sigla
  if (s === 'PLO' || s === 'PLC') return 'PLO'
  if (s === 'PDL') return 'PDL'
  if (s === 'REQ') return 'Requerimento'
  if (s === 'IND') return 'Indicacao'
  if (s === 'MOC') return 'Mocao'
  return 'Outros'
}

export function TimelineItem({ p }: { p: Atividade }) {
  return (
    <li className="relative">
      <span
        aria-hidden
        className={`absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-surface ${p.impacto === 'simbolica' ? 'hatch' : ''}`}
        style={{ background: `var(--${p.impacto})` }}
      />
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="tabular text-ink-3">{dateBR(p.data)}</span>
        <span className="font-semibold">{p.sigla} {p.numero}/{p.ano}</span>
        <Badge variant={p.impacto}>{p.impacto === 'simbolica' ? 'Simbólica' : 'Política pública'}</Badge>
        <span className="text-ink-3">{p.tema}</span>
      </div>
      <p className="mt-0.5 text-sm">{p.ementa}</p>
      <a href={p.url} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-xs text-accent hover:underline">
        <FileText className="h-3 w-3" aria-hidden /> Ver na Câmara
      </a>
    </li>
  )
}

function PresencaVotos({ v, recorte }: { v: Councilor; recorte: Recorte }) {
  const a = v.atuacao_plenario?.[recorte]
  const votos = v.atuacao_plenario?.ultimos_votos ?? []
  if (!a) return <p className="text-ink-2">Sem dados de plenário.</p>
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat
          label="Presença"
          value={pct(a.taxa_presenca_pct)}
          sub={a.sessoes_verificadas ? `${int(a.presencas)} de ${int(a.sessoes_verificadas)} sessões verificadas` : 'Nenhuma sessão verificável'}
        />
        <Stat label="Ausências justificadas" value={int(a.ausencias_justificadas)} />
        <Stat label="Ausências sem justificativa" value={int(a.ausencias_nao_justificadas)} />
        <Stat
          label="Votou com a maioria"
          value={pct(a.taxa_alinhamento_maioria_pct)}
          sub={a.votacoes_divergentes_consideradas ? `em ${int(a.votacoes_divergentes_consideradas)} votações não unânimes` : 'Sem votações divididas no período'}
        />
      </div>
      {a.sessoes_verificadas > 0 && (
        <div className="space-y-2">
          <StackBar
            height={10}
            label="Presenças e ausências"
            parts={[
              { label: 'Presente', value: a.presencas, color: 'var(--pres-presente)' },
              { label: 'Ausência justificada', value: a.ausencias_justificadas, color: 'var(--pres-just)', hatch: true },
              { label: 'Ausência não justificada', value: a.ausencias_nao_justificadas, color: 'var(--pres-nj)' },
            ]}
          />
          <Legend
            items={[
              { label: 'Presente', color: 'var(--pres-presente)' },
              { label: 'Ausência justificada', color: 'var(--pres-just)', hatch: true },
              { label: 'Ausência não justificada', color: 'var(--pres-nj)' },
            ]}
          />
        </div>
      )}
      <p className="text-xs text-ink-3">
        Sessões com ata escaneada sem texto ou não publicada e sem painel eletrônico não entram no denominador — ninguém é marcado ausente sem registro oficial.
        A concordância com a maioria considera apenas votações nominais com votos explícitos divergentes.
      </p>
      <div>
        <h4 className="mb-2 text-sm font-semibold">Últimos votos</h4>
        {votos.length === 0 ? <p className="text-sm text-ink-2">Nenhum voto individual registrado.</p> : <VotosTabela votos={votos} />}
      </div>
    </div>
  )
}

function VotosTabela({ votos }: { votos: UltimoVoto[] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-rule">
      <table className="w-full text-sm">
        <thead className="bg-surface-2 text-left text-xs text-ink-2">
          <tr>
            <th className="px-3 py-2 font-medium">Data</th>
            <th className="px-3 py-2 font-medium">Matéria</th>
            <th className="px-3 py-2 font-medium">Voto</th>
            <th className="px-3 py-2 font-medium">Fontes</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule">
          {votos.map((x, i) => (
            <tr key={i} className="align-top">
              <td className="tabular whitespace-nowrap px-3 py-2">{dateBR(x.data)}</td>
              <td className="px-3 py-2">
                <p className="font-medium">{x.materia}</p>
                <p className="line-clamp-2 text-xs text-ink-2">{x.ementa}</p>
                <p className="text-xs text-ink-3">
                  {x.tipo_votacao === 'nominal' ? 'Nominal' : 'Simbólica'}
                  {x.origem_voto === 'unanimidade_em_ata' ? ' · derivado de "por unanimidade" na ata' : ''} · {x.resultado}
                </p>
              </td>
              <td className="whitespace-nowrap px-3 py-2">
                <span className="inline-flex items-center gap-1.5">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: VOTO_COR[x.voto] }} />
                  {ROTULO_VOTO[x.voto] ?? x.voto}
                </span>
              </td>
              <td className="space-y-0.5 px-3 py-2 text-xs">
                <ExternalLink href={x.url_resultados} className="block">Painel</ExternalLink>
                {x.url_ata_pdf && <ExternalLink href={x.url_ata_pdf} className="block">Ata (PDF)</ExternalLink>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Diarias({ v, recorte }: { v: Councilor; recorte: Recorte }) {
  const d = v.diarias
  if (!d) return null
  const r = d[recorte]
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-4">
        <Stat label="Valor recebido" value={brl(r?.valor_total ?? 0)} />
        <Stat label="Diárias" value={int(r?.quantidade_diarias ?? 0)} />
        <Stat label="Registros" value={int(r?.registros ?? 0)} />
      </div>
      <p className="text-xs text-ink-3">Cruzamento por nome exato com o cadastro de diárias do portal; casos ambíguos não são atribuídos.</p>
      {d.registros_recentes.length > 0 && (
        <ul className="divide-y divide-rule text-sm">
          {d.registros_recentes.map((x, i) => (
            <li key={i} className="py-2">
              <div className="flex justify-between gap-3">
                <span className="tabular text-ink-3">{dateBR(x.data)} · {x.destino}</span>
                <span className="tabular font-medium">{brl(x.valor)}</span>
              </div>
              <p className="text-ink-2">{x.motivo}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
