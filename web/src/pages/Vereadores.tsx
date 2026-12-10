import { useDeferredValue, useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import type { Councilor, CouncilorsFile, Recorte } from '@/lib/types'
import { useJson } from '@/lib/data'
import { useDrawerParam } from '@/lib/app-state'
import { dateBR, int, normalize, pct, ROTULO_RECORTE } from '@/lib/format'
import { Badge, Button, Card, CardContent, Input, NativeSelect, Segmented } from '@/components/ui'
import { Legend, LoadState, SectionHeader, StackBar } from '@/components/common'

type Ordem = 'recentes' | 'plo' | 'alfabetica'

function ultimaData(v: Councilor, r: Recorte) {
  return v.recortes?.[r]?.ultimas_atividades[0]?.data ?? ''
}

export function VereadoresPage() {
  const f = useJson<CouncilorsFile>('councilors.json')
  const [recorte, setRecorte] = useState<Recorte>('90d')
  const [q, setQ] = useState('')
  const dq = useDeferredValue(q)
  const [ordem, setOrdem] = useState<Ordem>('recentes')

  const lista = useMemo(() => {
    const termo = normalize(dq.trim())
    const base = (f.data?.vereadores ?? []).filter(
      (v) => !termo || normalize(`${v.nome_parlamentar} ${v.partido} ${v.nome_civil ?? ''}`).includes(termo),
    )
    const tot = (v: Councilor) => v.recortes?.[recorte]?.total_proposicoes ?? 0
    return [...base].sort((a, b) => {
      if (ordem === 'alfabetica') return a.nome_parlamentar.localeCompare(b.nome_parlamentar, 'pt-BR')
      if (ordem === 'plo') return (b.recortes?.[recorte]?.plo_substantivos ?? 0) - (a.recortes?.[recorte]?.plo_substantivos ?? 0) || tot(b) - tot(a)
      return tot(b) - tot(a) || ultimaData(b, recorte).localeCompare(ultimaData(a, recorte))
    })
  }, [f.data, dq, ordem, recorte])

  return (
    <>
      <SectionHeader n={4} kicker="Raio-X dos Vereadores" title="O que cada vereador apresentou">
        Contagem factual de proposições registradas no sistema da Câmara (autor principal), sem notas nem rankings
        subjetivos. Clique em um card para ver o histórico completo, presença e votos.
      </SectionHeader>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Segmented
          label="Período"
          value={recorte}
          onChange={setRecorte}
          options={(['90d', 'ano_atual', 'mandato'] as Recorte[]).map((r) => ({ value: r, label: ROTULO_RECORTE[r] }))}
        />
        <div className="relative min-w-52 flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-3" aria-hidden />
          <Input className="pl-8" placeholder="Buscar por nome ou partido" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar vereador" />
        </div>
        <NativeSelect aria-label="Ordenar" value={ordem} onChange={(e) => setOrdem(e.target.value as Ordem)}>
          <option value="recentes">Mais ativos no período</option>
          <option value="plo">Mais projetos de lei substantivos</option>
          <option value="alfabetica">Ordem alfabética</option>
        </NativeSelect>
      </div>
      <Legend
        items={[
          { label: 'Políticas públicas / substantivas', color: 'var(--substantiva)' },
          { label: 'Homenagens, moções e denominações', color: 'var(--simbolica)', hatch: true },
        ]}
      />
      <LoadState loading={f.loading} error={f.error} h="h-96">
        {f.data && (
          <p className="mt-2 text-xs text-ink-3">Período "{ROTULO_RECORTE[recorte]}": desde {dateBR(f.data.recortes[recorte])}.</p>
        )}
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {lista.map((v) => <CouncilorCard key={v.id} v={v} recorte={recorte} />)}
        </div>
        {lista.length === 0 && f.data && <p className="mt-6 text-ink-2">Nenhum vereador encontrado.</p>}
      </LoadState>
    </>
  )
}

function CouncilorCard({ v, recorte }: { v: Councilor; recorte: Recorte }) {
  const { open } = useDrawerParam('vereador')
  const r = v.recortes?.[recorte]
  const pres = v.atuacao_plenario?.[recorte]
  const svs = r?.substantivas_vs_simbolicas
  return (
    <Card className="flex flex-col">
      <CardContent className="flex flex-1 flex-col gap-3">
        <div className="flex items-start gap-3">
          {v.foto ? (
            <img src={v.foto} alt={`Foto de ${v.nome_parlamentar}`} loading="lazy" className="h-14 w-14 shrink-0 rounded-full border border-rule object-cover" />
          ) : (
            <div aria-hidden className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-surface-2 text-lg font-semibold text-ink-2">
              {v.nome_parlamentar[0]}
            </div>
          )}
          <div className="min-w-0">
            <h3 className="font-semibold leading-tight">{v.nome_parlamentar}</h3>
            <p className="text-sm text-ink-2">{v.partido}{v.cargo_mesa ? ` · ${v.cargo_mesa}` : ''}</p>
            {r?.destaque && (
              <Badge className="mt-1 whitespace-normal text-left" variant={r.destaque.startsWith('Maioria') ? 'simbolica' : 'substantiva'}>{r.destaque}</Badge>
            )}
          </div>
        </div>
        <div className="grid grid-cols-3 gap-2 text-center">
          <div>
            <p className="tabular text-xl font-semibold">{int(r?.total_proposicoes ?? 0)}</p>
            <p className="text-[11px] text-ink-3">proposições</p>
          </div>
          <div>
            <p className="tabular text-xl font-semibold">{int(r?.plo_substantivos ?? 0)}</p>
            <p className="text-[11px] text-ink-3">PLs substantivos</p>
          </div>
          <div>
            <p className="tabular text-xl font-semibold">{pres?.sessoes_verificadas ? pct(pres.taxa_presenca_pct) : '—'}</p>
            <p className="text-[11px] text-ink-3">presença{pres?.sessoes_verificadas ? ` (${pres.sessoes_verificadas} sessões)` : ''}</p>
          </div>
        </div>
        {svs && (
          <div>
            <StackBar
              label={`${svs.substantivas} substantivas e ${svs.simbolicas} simbólicas`}
              parts={[
                { label: 'Substantivas', value: svs.substantivas, color: 'var(--substantiva)' },
                { label: 'Simbólicas', value: svs.simbolicas, color: 'var(--simbolica)', hatch: true },
              ]}
            />
            <p className="mt-1 flex justify-between text-xs text-ink-2">
              <span className="tabular">{int(svs.substantivas)} substantivas</span>
              <span className="tabular">{int(svs.simbolicas)} simbólicas</span>
            </p>
            {r && r.total_proposicoes > 0 && (
              <p className="mt-0.5 text-xs text-ink-3">{r.tipo_predominante}</p>
            )}
          </div>
        )}
        <div className="flex-1">
          <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Últimas 3 ações</h4>
          {r && r.ultimas_atividades.length ? (
            <ul className="space-y-1.5 text-sm">
              {r.ultimas_atividades.slice(0, 3).map((a) => (
                <li key={a.id} className="leading-snug">
                  <span className="tabular text-xs text-ink-3">{dateBR(a.data)} · {a.sigla} {a.numero}/{a.ano}</span>
                  <br />
                  <a href={a.url} target="_blank" rel="noopener noreferrer" className="line-clamp-3 hover:underline">{a.ementa_resumida}</a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-ink-3">Nenhuma proposição no período.</p>
          )}
        </div>
        <Button variant="outline" onClick={() => open(String(v.id))}>Ver histórico completo</Button>
      </CardContent>
    </Card>
  )
}
