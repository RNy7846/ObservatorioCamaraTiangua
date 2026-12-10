import { useState } from 'react'
import { useJson } from '@/lib/data'
import { reais, type CePrecos, type PrecoCamara, type PrecoItem, type PrecoReferencia } from '@/lib/ceara'
import { brl, dateBR, decimalBR, int } from '@/lib/format'
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, ExternalLink } from '@/components/ui'
import { LoadState } from '@/components/common'

/** Compras da Câmara com preço unitário muito acima do que outros órgãos da região pagaram pelo mesmo item. */
export function ComprasAtipicas({ ibge, titulo = true }: { ibge: string; titulo?: boolean }) {
  const d = useJson<CePrecos>('ce/precos.json')
  return (
    <LoadState loading={d.loading} error={d.error} h="h-40">
      {d.data && (d.data.camaras[ibge] ? <Conteudo dados={d.data} c={d.data.camaras[ibge]} titulo={titulo} /> : null)}
    </LoadState>
  )
}

function quantidade(q: number) {
  return Number.isInteger(q) ? int(q) : decimalBR(q)
}

function linkNota(dados: CePrecos, c: PrecoCamara, item: PrecoItem) {
  const dia = item.data.replace(/-/g, '')
  const params = new URLSearchParams({
    codigo_municipio: c.tce,
    exercicio_orcamento: `${item.data.slice(0, 4)}00`,
    data_liquidacao: `${dia}_${dia}`,
    numero_nota_fiscal: item.nota_fiscal,
  })
  return `${dados.fonte}?${params}`
}

function Conteudo({ dados, c, titulo }: { dados: CePrecos; c: PrecoCamara; titulo: boolean }) {
  const crit = dados.criterio
  const periodo = dados.periodo.de && dados.periodo.ate ? `${dateBR(dados.periodo.de)} a ${dateBR(dados.periodo.ate)}` : ''
  const totalExcesso = c.achados.reduce((s, a) => s + (a.excesso ?? 0), 0)
  return (
    <div className="space-y-4">
      <Card>
        {titulo && (
          <CardHeader>
            <CardTitle>Compras com preço fora do padrão</CardTitle>
            <CardDescription>
              Cada item das notas fiscais da Câmara de {c.nome} comparado com o mesmo item comprado por outros órgãos da Serra da
              Ibiapaba (outras Câmaras, Prefeituras, fundos e secretarias). Atualizado automaticamente com os dados do TCE-CE.
            </CardDescription>
          </CardHeader>
        )}
        <CardContent className={titulo ? 'space-y-3 text-sm text-ink-2' : 'space-y-3 pt-5 text-sm text-ink-2'}>
          <p>
            <strong className="text-ink">Regra fixa:</strong> aparece aqui o item que custou <strong className="text-ink">{decimalBR(crit.razao_minima).replace(',00', '')}× ou mais</strong> a mediana
            de pelo menos {crit.notas_minimas} notas fiscais de outros órgãos para a mesma descrição e unidade, com diferença de pelo menos{' '}
            {brl(reais(crit.excesso_minimo))} na nota. As compras da própria Câmara não entram na referência.
          </p>
          <p>
            <strong className="text-ink">Não é acusação.</strong> Descrição igual não garante produto igual: embalagem com mais unidades, marca,
            especificação, frete ou urgência mudam o preço. É um ponto de partida para conferir a nota fiscal, que está no link de cada item.
          </p>
          <p className="text-xs text-ink-3">
            Base: {int(c.itens)} itens de mercadoria comprados pela Câmara{periodo && ` (${periodo})`}; {int(c.itens_com_referencia)} deles têm preço
            de referência na região. Fonte: <ExternalLink href="https://api.tce.ce.gov.br/index.php/doc/73/itens_notas_fiscais">itens das notas fiscais no SIM do TCE-CE</ExternalLink>.
          </p>
        </CardContent>
      </Card>

      {c.achados.length === 0 ? (
        <Card>
          <CardContent className="py-5 text-sm sm:py-5">
            Nenhuma compra da Câmara de {c.nome} passou da regra no período: entre os {int(c.itens_com_referencia)} itens com referência, nenhum custou{' '}
            {decimalBR(crit.razao_minima).replace(',00', '')}× a mediana com diferença de {brl(reais(crit.excesso_minimo))} ou mais.
          </CardContent>
        </Card>
      ) : (
        <>
          <p className="text-sm text-ink-2">
            <strong className="text-ink">{c.achados.length} {c.achados.length === 1 ? 'compra' : 'compras'}</strong> acima da referência, somando{' '}
            <strong className="text-ink">{brl(reais(totalExcesso))}</strong> pagos além da mediana dos outros órgãos.
          </p>
          <div className="grid gap-3 lg:grid-cols-2">
            {c.achados.map((a) => (
              <Achado key={`${a.nota_fiscal}-${a.descricao}-${a.data}`} a={a} link={linkNota(dados, c, a)} />
            ))}
          </div>
        </>
      )}

      <MaioresPrecos dados={dados} c={c} />
    </div>
  )
}

function Achado({ a, link }: { a: PrecoItem; link: string }) {
  const ref = a.referencia as PrecoReferencia
  const [aberto, setAberto] = useState(false)
  return (
    <Card>
      <CardContent className="space-y-3 py-4 text-sm sm:py-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-semibold text-ink">{a.descricao}</p>
            <p className="text-xs text-ink-3">
              {dateBR(a.data)} · nota fiscal {a.nota_fiscal}
              {a.credor && <> · {a.credor}{a.doc && ` (${a.doc})`}</>}
            </p>
          </div>
          <Badge variant="warn" className="shrink-0">{decimalBR(a.razao ?? 0)}× a mediana</Badge>
        </div>
        <dl className="tabular grid grid-cols-2 gap-x-4 gap-y-1">
          <dt className="text-ink-2">Pago pela Câmara</dt>
          <dd className="text-right font-semibold text-ink">{brl(reais(a.valor_unitario))} / {a.unidade.toLowerCase()}</dd>
          <dt className="text-ink-2">Mediana dos outros órgãos</dt>
          <dd className="text-right text-ink">{brl(reais(ref.mediana))}</dd>
          <dt className="text-ink-2">Quantidade × diferença</dt>
          <dd className="text-right text-ink">{quantidade(a.quantidade)} × {brl(reais(a.valor_unitario - ref.mediana))}</dd>
          <dt className="text-ink-2">Pago além da mediana</dt>
          <dd className="text-right font-semibold text-ink">{brl(reais(a.excesso ?? 0))}</dd>
        </dl>
        <Faixa pago={a.valor_unitario} referencia={ref} />
        <p className="text-xs text-ink-3">
          Referência: {ref.notas} notas fiscais de {ref.municipios} {ref.municipios === 1 ? 'município' : 'municípios'}, de {brl(reais(ref.minimo))} a{' '}
          {brl(reais(ref.maximo))}.{' '}
          <button type="button" className="cursor-pointer text-accent hover:underline" onClick={() => setAberto((v) => !v)} aria-expanded={aberto}>
            {aberto ? 'Ocultar compras comparadas' : 'Ver compras comparadas'}
          </button>
          {' · '}
          <ExternalLink href={link}>nota no TCE-CE</ExternalLink>
        </p>
        {aberto && <Exemplos referencia={ref} />}
      </CardContent>
    </Card>
  )
}

/** Faixa de preços pagos pelos outros órgãos (mínimo–máximo), a mediana e o preço desta compra, na mesma escala. */
function Faixa({ pago, referencia: ref }: { pago: number; referencia: PrecoReferencia }) {
  const topo = Math.max(pago, ref.maximo) * 1.04
  const x = (v: number) => `${(v / topo) * 100}%`
  return (
    <div aria-hidden className="relative h-6">
      <div className="absolute top-1/2 h-px w-full -translate-y-1/2 bg-rule" />
      <div
        className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-[color-mix(in_srgb,var(--ink-3)_45%,transparent)]"
        style={{ left: x(ref.minimo), width: `calc(${x(ref.maximo)} - ${x(ref.minimo)})`, minWidth: 2 }}
      />
      <div className="absolute top-0.5 h-5 w-0.5 bg-ink-2" style={{ left: x(ref.mediana) }} />
      <div className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-[var(--warning)]" style={{ left: x(pago) }} />
    </div>
  )
}

function Exemplos({ referencia: ref_ }: { referencia: PrecoReferencia }) {
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full text-xs">
        <thead className="text-left text-ink-3">
          <tr>
            <th className="py-1 pr-2">Data</th>
            <th className="py-1 pr-2">Quem comprou</th>
            <th className="py-1 pr-2">Descrição na nota</th>
            <th className="py-1 text-right">Preço unitário</th>
          </tr>
        </thead>
        <tbody>
          {ref_.exemplos.map((e, i) => (
            <tr key={i} className="border-t border-rule">
              <td className="py-1 pr-2 whitespace-nowrap">{dateBR(e.data)}</td>
              <td className="py-1 pr-2">{e.orgao === 'Câmara' ? `Câmara de ${e.municipio}` : `${e.municipio} (outro órgão)`}</td>
              <td className="py-1 pr-2">{e.descricao} <span className="text-ink-3">({e.unidade.toLowerCase()})</span></td>
              <td className="py-1 text-right whitespace-nowrap">{brl(reais(e.valor_unitario))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {ref_.notas > ref_.exemplos.length && <p className="mt-1 text-ink-3">As {ref_.exemplos.length} compras mais recentes de {ref_.notas} notas.</p>}
    </div>
  )
}

function MaioresPrecos({ dados, c }: { dados: CePrecos; c: PrecoCamara }) {
  if (!c.maiores_precos.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Maiores preços unitários pagos pela Câmara</CardTitle>
        <CardDescription>
          Os {c.maiores_precos.length} itens mais caros por unidade nas notas fiscais. Item caro sem compra parecida na região não tem mediana para
          comparar, mas aparece aqui.
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="tabular w-full text-sm">
          <thead className="text-left text-xs text-ink-3">
            <tr>
              <th className="py-2 pr-3 font-medium">Data</th>
              <th className="py-2 pr-3 font-medium">Item</th>
              <th className="py-2 pr-3 text-right font-medium">Qtd.</th>
              <th className="py-2 pr-3 text-right font-medium">Preço unitário</th>
              <th className="py-2 text-right font-medium">Outros órgãos (mediana)</th>
            </tr>
          </thead>
          <tbody>
            {c.maiores_precos.map((m) => (
              <tr key={`${m.nota_fiscal}-${m.descricao}-${m.data}`} className="border-t border-rule align-top">
                <td className="py-2 pr-3 whitespace-nowrap text-ink-2">{dateBR(m.data)}</td>
                <td className="py-2 pr-3">
                  <span className="text-ink">{m.descricao}</span>
                  <span className="block text-xs text-ink-3">
                    {m.credor ?? 'credor não identificado'} · <ExternalLink href={linkNota(dados, c, m)}>nota {m.nota_fiscal}</ExternalLink>
                  </span>
                </td>
                <td className="py-2 pr-3 text-right whitespace-nowrap">{quantidade(m.quantidade)} {m.unidade.toLowerCase()}</td>
                <td className="py-2 pr-3 text-right font-semibold whitespace-nowrap">{brl(reais(m.valor_unitario))}</td>
                <td className="py-2 text-right whitespace-nowrap text-ink-2">
                  {m.referencia ? `${brl(reais(m.referencia.mediana))} (${m.referencia.notas} notas)` : <span className="text-ink-3">sem compra comparável</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}
