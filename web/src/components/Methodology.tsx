import type { Metadata } from '@/lib/types'
import { brl, dateTimeBR, int, MESES } from '@/lib/format'
import { ExternalLink } from '@/components/ui'

export function Methodology({ meta }: { meta: Metadata | null }) {
  return (
    <div className="space-y-5 text-sm leading-relaxed text-ink">
      <section>
        <h4 className="mb-1 font-semibold">De onde vêm os dados</h4>
        <p className="text-ink-2">
          Um robô (GitHub Actions) roda todo dia às 06h (horário de Brasília), baixa as exportações oficiais do{' '}
          <ExternalLink href="https://camaratiangua.ce.gov.br/transparencia/">Portal da Transparência da Câmara</ExternalLink>{' '}
          (despesas, contratos, diárias, leis, proposições, sessões), valida cada registro e publica arquivos JSON
          estáticos. Nenhum dado é digitado à mão. Cada registro traz o link para o documento oficial.
        </p>
        {meta && (
          <ul className="mt-2 list-inside list-disc text-ink-2">
            <li>Última execução: {dateTimeBR(meta.ultima_atualizacao)}</li>
            {meta.ultima_sincronizacao_completa && meta.ultima_sincronizacao_completa !== meta.ultima_atualizacao && (
              <li>Última sincronização com todas as fontes íntegras: {dateTimeBR(meta.ultima_sincronizacao_completa)}</li>
            )}
            <li>População: {meta.populacao.fonte}</li>
          </ul>
        )}
      </section>

      <section>
        <h4 className="mb-1 font-semibold">Gastos</h4>
        <ul className="list-inside list-disc space-y-1 text-ink-2">
          <li>
            <strong>Empenhado</strong> = valor reservado no orçamento; <strong>liquidado</strong> = serviço/bem entregue e
            conferido; <strong>pago</strong> = dinheiro que saiu do caixa. Os KPIs usam o valor pago.
          </li>
          <li>Custo por habitante = total pago no ano ÷ população estimada pelo IBGE para aquele ano.</li>
          <li>
            As 7 macrocategorias vêm de um dicionário público (<code>etl/mappings.py</code>) baseado no elemento de despesa
            da contabilidade pública, refinado por palavras-chave do objeto. A regra aplicada fica gravada em cada registro.
          </li>
          <li>
            Mês atípico: pagamento mensal acima da média do ano + 1,5 desvio-padrão. É um alerta estatístico, não um
            indício de irregularidade — 13º salário e contratos anuais costumam gerar picos.
          </li>
          <li>
            Folha de pagamento e encargos são publicados sem credor individual; aparecem como “não informado na fonte” e
            ficam fora do ranking de fornecedores. CPFs são exibidos apenas com a máscara publicada pela Câmara (LGPD).
          </li>
        </ul>
      </section>

      <section>
        <h4 className="mb-1 font-semibold">Leis: simbólicas × substantivas</h4>
        <p className="text-ink-2">
          Classificação automática e auditável, por regras explícitas: são <strong>simbólicas</strong> as normas que
          denominam ruas e prédios, concedem títulos e medalhas, instituem datas comemorativas, declaram utilidade pública
          ou são moções. As demais (saúde, educação, orçamento, tributos, estrutura administrativa, obras…) são{' '}
          <strong>substantivas</strong>. Quando a própria Câmara classifica a matéria (ex.: “Moção de Pesar”, “Título de
          Cidadão”), essa classificação oficial prevalece. Cada lei mostra o motivo da classificação.
        </p>
      </section>

      <section>
        <h4 className="mb-1 font-semibold">Plenário: presença e votações</h4>
        <ul className="list-inside list-disc space-y-1 text-ink-2">
          <li>
            A fonte principal é o <strong>painel eletrônico oficial</strong> da Câmara (presença registrada e voto de cada
            vereador). Quando não há painel, usamos a ata em PDF com texto pesquisável.
          </li>
          <li>
            <strong>Votação nominal</strong>: cada vereador registra Sim, Não ou Abstenção, e o voto individual é público.{' '}
            <strong>Votação simbólica</strong>: o presidente pergunta se há oposição e proclama o resultado; não existe voto
            individual registrado. Por isso, nunca atribuímos votos individuais a partir de frases como “aprovado por
            maioria”. Só derivamos votos de uma simbólica quando a ata diz literalmente “por unanimidade” e a lista de
            presentes foi verificada — e marcamos esses votos como “unanimidade em ata”.
          </li>
          <li>
            O presidente da sessão só vota em caso de empate; aparece como “Presidência (não vota)”, não como falta.
          </li>
          <li>
            Sessões com ata não publicada ou escaneada sem texto, e sem painel, ficam como “sem dados verificáveis”: ninguém
            é marcado ausente e elas saem do cálculo da taxa de presença. Vereadores afastados (licença) aparecem como
            “sem registro”, nunca como falta.
          </li>
          <li>
            Concordância com a maioria considera só votações nominais em que houve divergência (alguém votou diferente) e
            o vereador votou explicitamente.
          </li>
        </ul>
      </section>

      <section>
        <h4 className="mb-1 font-semibold">Diárias por vereador</h4>
        <p className="text-ink-2">
          Somadas apenas quando o nome do beneficiário é idêntico ao “Nome Civil” do perfil oficial do vereador (ou a uma
          variante documentada em <code>etl/councilor_aliases.py</code>). Sem correspondência inequívoca, o bloco não aparece.
        </p>
      </section>

      {meta?.conferencia_tce && (
        <section>
          <h4 className="mb-1 font-semibold">Conferência com o TCE-CE ({meta.conferencia_tce.ano})</h4>
          <p className="mb-2 text-ink-2">{meta.conferencia_tce.observacao}</p>
          <div className="overflow-x-auto">
            <table className="tabular w-full text-xs">
              <thead className="text-left text-ink-3">
                <tr>
                  <th className="py-1">Mês</th>
                  <th className="py-1 text-right">Empenhado (portal)</th>
                  <th className="py-1 text-right">Empenhado (TCE)</th>
                  <th className="py-1 text-right">Notas portal / TCE</th>
                </tr>
              </thead>
              <tbody>
                {meta.conferencia_tce.meses.map((l) => (
                  <tr key={l.mes} className="border-t border-rule">
                    <td className="py-1">{MESES[l.mes - 1]}</td>
                    <td className="py-1 text-right">{brl(l.portal_empenhado)}</td>
                    <td className="py-1 text-right">{l.tce_empenhado == null ? 'indisponível' : brl(l.tce_empenhado)}</td>
                    <td className="py-1 text-right">
                      {int(l.portal_quantidade)} / {l.tce_quantidade == null ? '—' : int(l.tce_quantidade)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section>
        <h4 className="mb-1 font-semibold">Limites</h4>
        <p className="text-ink-2">
          Reproduzimos o que a Câmara publica. Se um dado está atrasado, incompleto ou errado na origem, ele aparece assim
          aqui. A documentação técnica completa das fontes está em <code>docs/data_sources.md</code> no repositório.
        </p>
      </section>
    </div>
  )
}
