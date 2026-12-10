import { useCallback, useDeferredValue, useMemo, useState } from 'react'
import { FileText, Search } from 'lucide-react'
import type { Law, Proposition, Summary } from '@/lib/types'
import { dateBR, int, MESES, normalize } from '@/lib/format'
import { useJson } from '@/lib/data'
import { EChart, baseOption, type Tokens } from '@/components/charts/EChart'
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, NativeSelect, Segmented } from '@/components/ui'
import { Legend, LoadState, SectionHeader } from '@/components/common'

type LawsFile = { items: Law[]; projetos: Proposition[] }

export function LawsSection({ summary, ano }: { summary: Summary; ano: number }) {
  const [modo, setModo] = useState<'mes' | 'ano'>('mes')
  const porAno = summary.leis.por_ano
  const atual = porAno[String(ano)]
  const anos = Object.keys(porAno).sort()

  const buildStack = useCallback(
    (t: Tokens) => {
      const cats = modo === 'mes' ? MESES : anos
      const subs = modo === 'mes' ? (atual?.por_mes ?? []).map((m) => m.substantivas) : anos.map((a) => porAno[a].substantivas)
      const simb = modo === 'mes' ? (atual?.por_mes ?? []).map((m) => m.simbolicas) : anos.map((a) => porAno[a].simbolicas)
      return {
        ...baseOption(t),
        grid: { left: 8, right: 8, top: 12, bottom: 8, containLabel: true },
        tooltip: { ...baseOption(t).tooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
        xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: t.axis } }, axisTick: { show: false }, axisLabel: { color: t.ink3 } },
        yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: t.grid } }, axisLabel: { color: t.ink3 } },
        series: [
          {
            name: 'Políticas públicas / substantivas',
            type: 'bar',
            stack: 'leis',
            barMaxWidth: 34,
            data: subs,
            itemStyle: { color: t.substantiva, borderColor: t.surface, borderWidth: 1 },
          },
          {
            name: 'Denominações e homenagens',
            type: 'bar',
            stack: 'leis',
            barMaxWidth: 34,
            data: simb,
            itemStyle: {
              color: t.simbolica,
              borderColor: t.surface,
              borderWidth: 1,
              borderRadius: [4, 4, 0, 0],
              decal: { symbol: 'rect', dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: Math.PI / 4, color: 'rgba(0,0,0,.18)' },
            },
          },
        ],
      }
    },
    [modo, atual, anos, porAno],
  )

  const temas = atual?.por_tema ?? []
  const buildTemas = useCallback(
    (t: Tokens) => ({
      ...baseOption(t),
      grid: { left: 8, right: 40, top: 4, bottom: 4, containLabel: true },
      tooltip: { ...baseOption(t).tooltip },
      xAxis: { type: 'value', show: false },
      yAxis: {
        type: 'category',
        inverse: true,
        data: temas.map((x) => x.tema),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: t.ink2, fontSize: 12 },
      },
      series: [
        {
          type: 'bar',
          name: 'Leis',
          barMaxWidth: 16,
          data: temas.map((x) => ({
            value: x.quantidade,
            itemStyle: {
              color: x.tema === 'Homenagens e Títulos' ? t.simbolica : t.substantiva,
              borderRadius: [0, 4, 4, 0],
            },
          })),
          label: { show: true, position: 'right', color: t.ink2, fontSize: 11 },
        },
      ],
    }),
    [temas],
  )

  return (
    <section className="mt-12">
      <SectionHeader n={3} kicker="Produção legislativa" title="O que a Câmara aprova">
        Leis, leis complementares, decretos legislativos e resoluções publicados na Coletânea de Leis da Câmara,
        classificados automaticamente entre políticas públicas e atos simbólicos.
      </SectionHeader>
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>Políticas públicas × homenagens e denominações</CardTitle>
              <CardDescription>{modo === 'mes' ? `Normas publicadas por mês em ${ano}` : 'Normas publicadas por ano'}</CardDescription>
            </div>
            <Segmented label="Agrupar por" value={modo} onChange={setModo} options={[{ value: 'mes', label: 'Por mês' }, { value: 'ano', label: 'Por ano' }]} />
          </CardHeader>
          <CardContent>
            <Legend
              items={[
                { label: 'Políticas públicas / substantivas', color: 'var(--substantiva)' },
                { label: 'Denominações e homenagens', color: 'var(--simbolica)', hatch: true },
              ]}
            />
            <EChart ariaLabel="Barras empilhadas de leis substantivas e simbólicas" height={300} build={buildStack} />
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Distribuição por tema em {ano}</CardTitle>
            <CardDescription>Tema principal de cada norma (palavras-chave da ementa).</CardDescription>
          </CardHeader>
          <CardContent>
            {temas.length ? (
              <EChart ariaLabel="Barras horizontais de leis por tema" height={300} build={buildTemas} />
            ) : (
              <p className="text-ink-2">Sem normas no ano.</p>
            )}
          </CardContent>
        </Card>
      </div>
      <LawsFeed ano={ano} />
    </section>
  )
}

function ImpactoBadge({ impacto, motivo }: { impacto: 'simbolica' | 'substantiva'; motivo?: string }) {
  return (
    <Badge variant={impacto} title={motivo}>
      <span aria-hidden className={impacto === 'simbolica' ? 'swatch hatch h-2 w-2 rounded-full' : 'swatch h-2 w-2 rounded-full'} style={{ background: `var(--${impacto})` }} />
      {impacto === 'simbolica' ? 'Homenagem/denominação' : 'Política pública'}
    </Badge>
  )
}

export function LawsFeed({ ano }: { ano: number }) {
  const file = useJson<LawsFile>('laws.json')
  const [aba, setAba] = useState<'leis' | 'projetos'>('leis')
  const [q, setQ] = useState('')
  const dq = useDeferredValue(q)
  const [impacto, setImpacto] = useState('')
  const [tema, setTema] = useState('')
  const [anoFiltro, setAnoFiltro] = useState<string>(String(ano))
  const [limite, setLimite] = useState(20)

  const temas = useMemo(() => {
    const s = new Set<string>()
    for (const l of file.data?.items ?? []) s.add(l.tema_principal)
    for (const p of file.data?.projetos ?? []) s.add(p.tema_principal)
    return [...s].sort()
  }, [file.data])

  const lista = useMemo(() => {
    const termo = normalize(dq.trim())
    const base: (Law | Proposition)[] =
      aba === 'leis'
        ? (file.data?.items ?? []).filter((l) => !anoFiltro || String(l.ano) === anoFiltro)
        : (file.data?.projetos ?? []).filter((p) => p.em_tramitacao)
    return base.filter(
      (x) =>
        (!impacto || x.tipo_impacto === impacto) &&
        (!tema || x.tema_principal === tema) &&
        (!termo || normalize(`${x.ementa} ${x.numero} ${'autor' in x ? x.autor : ''}`).includes(termo)),
    )
  }, [file.data, aba, dq, impacto, tema, anoFiltro])

  const anosLeis = useMemo(() => [...new Set((file.data?.items ?? []).map((l) => l.ano))].sort((a, b) => b - a), [file.data])

  return (
    <Card className="mt-4">
      <CardHeader className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Feed de leis e projetos</CardTitle>
            <CardDescription>Busca instantânea na ementa. Cada item leva ao documento oficial.</CardDescription>
          </div>
          <Segmented
            label="Tipo de conteúdo"
            value={aba}
            onChange={(v) => {
              setAba(v)
              setLimite(20)
            }}
            options={[{ value: 'leis', label: 'Leis aprovadas' }, { value: 'projetos', label: 'Projetos em tramitação' }]}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-56 flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-3" aria-hidden />
            <Input className="pl-8" placeholder="Buscar por palavra-chave (ex.: saúde, rua, escola)…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar" />
          </div>
          {aba === 'leis' && (
            <NativeSelect aria-label="Ano" value={anoFiltro} onChange={(e) => setAnoFiltro(e.target.value)}>
              <option value="">Todos os anos</option>
              {anosLeis.map((a) => <option key={a} value={a}>{a}</option>)}
            </NativeSelect>
          )}
          <NativeSelect aria-label="Impacto" value={impacto} onChange={(e) => setImpacto(e.target.value)}>
            <option value="">Todos os impactos</option>
            <option value="substantiva">Políticas públicas</option>
            <option value="simbolica">Homenagens/denominações</option>
          </NativeSelect>
          <NativeSelect aria-label="Tema" value={tema} onChange={(e) => setTema(e.target.value)}>
            <option value="">Todos os temas</option>
            {temas.map((t) => <option key={t}>{t}</option>)}
          </NativeSelect>
        </div>
      </CardHeader>
      <CardContent>
        <LoadState loading={file.loading} error={file.error}>
          <p className="mb-3 text-sm text-ink-2"><span className="tabular">{int(lista.length)}</span> resultados</p>
          <ul className="divide-y divide-rule">
            {lista.slice(0, limite).map((x) => (
              <li key={x.id} className="py-3">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-semibold">
                    {'sigla' in x ? `${x.sigla} ${x.numero}/${x.ano}` : `${x.tipo} nº ${x.numero}/${x.ano}`}
                  </span>
                  <span className="tabular text-ink-3">{dateBR(x.data)}</span>
                  <ImpactoBadge impacto={x.tipo_impacto} motivo={x.motivo_classificacao} />
                  {x.tags.filter((t) => t !== 'Homenagens e Títulos').slice(0, 2).map((t) => <Badge key={t} variant="outline">{t}</Badge>)}
                  {'autor' in x && <span className="text-ink-3">· {x.autor}</span>}
                </div>
                <p className="mt-1 text-sm leading-relaxed">{x.ementa}</p>
                <a href={x.url} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 text-sm text-accent hover:underline">
                  <FileText className="h-3.5 w-3.5" aria-hidden />
                  {x.url_tipo === 'detalhe' ? 'Ver documento oficial' : 'Ver na consulta oficial'}
                </a>
              </li>
            ))}
          </ul>
          {lista.length > limite && (
            <Button variant="outline" className="mt-3 w-full" onClick={() => setLimite((l) => l + 30)}>
              Mostrar mais ({int(lista.length - limite)} restantes)
            </Button>
          )}
        </LoadState>
      </CardContent>
    </Card>
  )
}
