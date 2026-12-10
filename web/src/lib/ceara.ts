/* Dados das 184 Câmaras do Ceará (API do TCE-CE), gerados por etl/ceara.py.
 * Atenção: todos os valores monetários desses arquivos estão em CENTAVOS (inteiros). */

export interface CeCredor {
  credor: string
  doc: string | null
  tipo_doc: 'cpf' | 'cnpj' | null
  empenhado: number
  pago: number
  empenhos: number
}

export interface CeAnoIndice {
  ultimo_mes: number | null
  pago: number | null
  empenhado: number | null
  pago_mensal: (number | null)[]
  pago_acumulado?: (number | null)[]
  categorias: Record<string, number>
  top_credor: CeCredor | null
}

export interface CeEntrada {
  ibge: string
  tce: string
  nome: string
  slug: string
  populacao: number | null
  populacao_ano: number | null
  orgao: { codigo: string; nome: string } | null
  anos: Record<string, CeAnoIndice>
  comparacao_ano_anterior: CeComparacao | null
  consultas: Record<string, number>
  atualizado_em: string | null
}

export interface CeComparacao {
  periodo: string
  pago_atual: number
  pago_anterior: number
  variacao: number
}

export interface CeIndice {
  versao: number
  gerado_em: string
  exercicios: number[]
  corte_comum: Record<string, number | null>
  carga: { consultas_previstas: number; consultas_feitas: number }
  execucao: { inicio: string; fim?: string; consultas: number; falhas: number; interrompida_por: string | null }
  fontes: { tce: string; metodos: string[]; ibge: string }
  regiao?: { nome: string; fonte: string } | null
  municipios: CeEntrada[]
}

export interface CeMes {
  mes: number
  consultado: boolean
  com_dados: boolean
  empenhado: number | null
  liquidado: number | null
  pago: number | null
  pago_acumulado?: number | null
}

export interface CeResumoAno {
  ano: number
  ultimo_mes: number | null
  meses: CeMes[]
  acumulado?: { empenhado: number; liquidado: number; pago: number }
  categorias?: Record<string, number>
  elementos?: { elemento: string; categoria: string; pago: number; empenhado: number }[]
  meses_consultados?: number
  credores: {
    top: CeCredor[]
    total_credores: number
    pago_sem_empenho_identificado: number
    cobertura: { meses_empenhos: number; meses_pagamentos: number }
  }
}

export interface CeEmpenho {
  k: string
  data: string
  credor: string
  doc: string | null
  tipo_doc: 'cpf' | 'cnpj' | null
  elemento: string
  valor: number
  historico: string
  modalidade: string | null
  licitacao: string | null
  contrato: string | null
  categoria?: string
}

export interface CeMunicipio {
  municipio: { ibge: string; tce: string; nome: string; slug: string; populacao: number | null; populacao_ano: number | null }
  orgao: Record<string, { codigo: string; nome: string } | null>
  coleta: Record<string, Record<string, { em: string; status: 'ok' | 'vazio'; n?: number }>>
  balancete: Record<string, unknown[][]>
  empenhos: Record<string, CeEmpenho[]>
  pagamentos: Record<string, Record<string, number>>
  resumo: { anos: Record<string, CeResumoAno>; comparacao_ano_anterior: CeComparacao | null }
  atualizado_em: string
}

export const reais = (centavos: number | null | undefined) => (centavos == null ? null : centavos / 100)

/** Pago acumulado no ano até o mês `corte` (do balancete daquele mês). null se ainda não coletado. */
export function pagoAte(a: CeAnoIndice | undefined, corte: number | null): number | null {
  if (!a || !corte) return null
  const v = a.pago_acumulado?.[corte - 1]
  if (v != null) return v
  return a.ultimo_mes === corte ? a.pago : null
}

export function mediana(xs: number[]): number | null {
  if (!xs.length) return null
  const s = [...xs].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

/** Elemento '3.3.90.39' → rótulo curto da Portaria STN/SOF 163/2001 (os mais comuns em Câmaras). */
export const ROTULO_ELEMENTO: Record<string, string> = {
  '3.1.90.04': 'Contratação por tempo determinado',
  '3.1.90.11': 'Vencimentos e vantagens fixas',
  '3.1.90.13': 'Obrigações patronais',
  '3.1.90.16': 'Outras despesas variáveis de pessoal',
  '3.1.90.94': 'Indenizações trabalhistas',
  '3.3.90.08': 'Benefícios assistenciais',
  '3.3.90.14': 'Diárias',
  '3.3.90.30': 'Material de consumo',
  '3.3.90.33': 'Passagens e locomoção',
  '3.3.90.35': 'Serviços de consultoria',
  '3.3.90.36': 'Serviços de terceiros – pessoa física',
  '3.3.90.39': 'Serviços de terceiros – pessoa jurídica',
  '3.3.90.40': 'Serviços de TI e comunicação',
  '3.3.90.46': 'Auxílio-alimentação',
  '3.3.90.47': 'Obrigações tributárias',
  '3.3.90.92': 'Despesas de exercícios anteriores',
  '3.3.90.93': 'Indenizações e restituições',
  '4.4.90.51': 'Obras e instalações',
  '4.4.90.52': 'Equipamentos e material permanente',
}

// ---------------------------------------------------------------- compras com preço fora do padrão (ce/precos.json)
export interface PrecoExemplo {
  municipio: string
  orgao: 'Câmara' | 'outro órgão'
  data: string
  descricao: string
  unidade: string
  valor_unitario: number // centavos
}

export interface PrecoReferencia {
  mediana: number
  minimo: number
  maximo: number
  notas: number
  municipios: number
  exemplos: PrecoExemplo[]
}

export interface PrecoItem {
  data: string
  descricao: string
  unidade: string
  quantidade: number
  valor_unitario: number
  total: number
  nota_fiscal: string
  empenho: string
  data_empenho: string
  credor: string | null
  doc: string | null
  referencia: PrecoReferencia | null
  razao?: number
  excesso?: number
}

export interface PrecoCamara {
  ibge: string
  tce: string
  nome: string
  slug: string
  itens: number
  itens_com_referencia: number
  achados: PrecoItem[]
  maiores_precos: PrecoItem[]
}

export interface CePrecos {
  gerado_em: string
  regiao: string
  periodo: { de: string | null; ate: string | null }
  criterio: { razao_minima: number; notas_minimas: number; excesso_minimo: number }
  base: { itens_regiao: number; itens_camaras: number; municipios_com_dados: string[] }
  fonte: string
  camaras: Record<string, PrecoCamara>
}
