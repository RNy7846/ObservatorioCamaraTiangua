// Tipos dos JSONs gerados pelo ETL (etl/run.py)

export type StatusFonte = 'ok' | 'parcial' | 'erro' | 'nao_executado'

export interface Metadata {
  ultima_atualizacao: string
  ultima_sincronizacao_completa?: string | null
  data_referencia: string
  status_geral: 'ok' | 'parcial' | 'erro'
  fontes: Record<string, { status: StatusFonte; registros: number; mensagens: string[]; urls_oficiais: string[] }>
  arquivos: Record<string, { status: string; registros: number; mensagem: string }>
  conferencia_tce: null | {
    ano: number
    fonte: string
    observacao: string
    meses: { mes: number; portal_quantidade: number; portal_empenhado: number; tce_quantidade: number | null; tce_empenhado: number | null }[]
    total_portal: number
    total_tce: number
  }
  portal_oficial: string
  populacao: { valores: Record<string, number>; fonte: string }
  conectividade?: { verificado_em: string; camara_ok: number; camara_total: number; alerta: string | null }
}

export interface SerieMes {
  mes: number
  empenhado: number
  liquidado: number
  pago: number
  media_movel_3m: number
  atipico: boolean
}

export interface AnoFinanceiro {
  ano: number
  ultimo_mes_com_dado: number
  total_empenhado: number
  total_liquidado: number
  total_pago: number
  populacao: number
  populacao_ano_referencia: number
  custo_per_capita: number | null
  variacao_yoy: null | { periodo: string; pago_anterior: number; variacao_pct: number }
  serie_mensal: SerieMes[]
  limiar_atipico: number
  por_categoria: { categoria: string; valor: number; pct: number }[]
  top_fornecedores: { fornecedor: string; documento: string | null; valor: number; pct: number; pct_acumulado: number }[]
  pago_credor_nao_informado: number
  n_pagamentos: number
}

export interface LeisAno {
  total: number
  substantivas: number
  simbolicas: number
  pct_substantivas: number
  por_mes: { mes: number; substantivas: number; simbolicas: number }[]
  por_tema: { tema: string; quantidade: number }[]
  por_tipo: Record<string, number>
}

export interface Cobertura {
  total: number
  verificaveis: number
  por_status_leitura: Record<string, number>
  por_status_ata: Record<string, number>
  votacoes: number
  votacoes_nominais: number
  votacoes_simbolicas: number
  votacoes_com_divergencia: number
}

export interface Summary {
  gerado_em: string
  populacao_fonte: string
  financeiro: {
    anos: number[]
    ano_padrao: number
    por_ano: Record<string, AnoFinanceiro>
    contratos: { vigentes: number; valor_vigentes: number; por_ano: Record<string, number> }
  }
  leis: { por_ano: Record<string, LeisAno> }
  plenario: Record<Recorte, Cobertura>
}

export interface Expense {
  id: string
  etapa: 'empenho' | 'liquidacao' | 'pagamento'
  data: string
  ano: number
  mes: number
  numero: string
  processo: string
  natureza: string
  elemento: string
  credor: string
  documento: string | null
  documento_tipo: 'cpf' | 'cnpj' | null
  objeto: string
  fonte_recurso: string
  valor: number
  valor_centavos: number
  categoria: string
  regra_categoria: string
  url_fonte: string
}

export interface Contract {
  id: string
  numero: string
  data: string | null
  ano: number | null
  vigencia_inicio: string | null
  vigencia_fim: string | null
  vigente: boolean
  fornecedor: string
  documento: string | null
  objeto: string
  modalidade: string
  licitacao: string
  processo: string
  aditivos: number
  valor_original: number
  valor_atualizado: number
  url: string
  url_tipo: 'detalhe' | 'consulta'
}

export type Impacto = 'simbolica' | 'substantiva'

export interface Law {
  id: string
  tipo: string
  tipo_codigo: string
  numero: string
  ano: number
  data: string | null
  ementa: string
  tipo_impacto: Impacto
  motivo_classificacao: string
  tags: string[]
  tema_principal: string
  url: string
  url_tipo: 'detalhe' | 'consulta'
}

export interface Proposition {
  id: string
  tipo: string
  sigla: string
  classificacao: string
  numero: string
  ano: number
  data: string | null
  autor: string
  vereador_id: number | null
  ementa: string
  em_tramitacao: boolean
  tipo_impacto: Impacto
  motivo_classificacao: string
  tags: string[]
  tema_principal: string
  url: string
  url_tipo: 'detalhe' | 'consulta'
}

export type Recorte = '90d' | 'ano_atual' | 'mandato'

export interface Atividade {
  id: string
  data: string | null
  sigla: string
  tipo: string
  numero: string
  ano: number
  ementa: string
  ementa_resumida: string
  tema: string
  impacto: Impacto
  em_tramitacao: boolean
  url: string
}

export interface RecorteProposicoes {
  inicio: string
  total_proposicoes: number
  por_tipo: Record<'PLO' | 'PDL' | 'Requerimento' | 'Indicacao' | 'Mocao' | 'Outros', number>
  substantivas_vs_simbolicas: { substantivas: number; simbolicas: number; pct_substantivas: number | null; pct_simbolicas: number | null }
  plo_substantivos: number
  top_temas: { tema: string; quantidade: number }[]
  tipo_predominante: string
  destaque: string | null
  ultimas_atividades: Atividade[]
}

export interface PlenarioRecorte {
  sessoes_verificadas: number
  presencas: number
  ausencias_justificadas: number
  ausencias_nao_justificadas: number
  taxa_presenca_pct: number | null
  votacoes_divergentes_consideradas: number
  taxa_alinhamento_maioria_pct: number | null
}

export interface UltimoVoto {
  data: string
  sessao_id: number
  sessao: string
  materia: string
  ementa: string
  voto: Voto
  origem_voto: string
  resultado: string
  tipo_votacao: string
  houve_divergencia: boolean
  url_resultados: string
  url_ata_pdf: string | null
}

export interface Councilor {
  id: number
  nome_parlamentar: string
  partido: string
  foto: string | null
  url_perfil: string
  url_materias: string
  nome_civil?: string
  email?: string
  cargo_mesa?: string | null
  recortes: Record<Recorte, RecorteProposicoes> | null
  proposicoes: Atividade[]
  diarias: null | (Record<Recorte, { registros: number; quantidade_diarias: number; valor_total: number }> & {
    registros_recentes: { data: string | null; numero: string; destino: string; quantidade: number; valor: number; motivo: string }[]
  })
  atuacao_plenario: Record<Recorte, PlenarioRecorte> & PlenarioRecorte & { ultimos_votos: UltimoVoto[] }
}

export interface CouncilorsFile {
  gerado_em: string
  recortes: Record<Recorte, string>
  vereadores: Councilor[]
}

export type EstadoPresenca = 'presente' | 'ausencia_justificada' | 'ausencia_nao_justificada' | 'nao_consta'
export type Voto = 'sim' | 'nao' | 'abstencao' | 'ausente' | 'nao_votou' | 'nao_votou_presidencia'

export interface Trecho {
  texto: string
  fonte: 'painel_presenca' | 'painel_resultados' | 'ata_pdf'
  pagina: number | null
  url: string | null
}

export interface Presenca {
  nome: string
  partido: string
  estado: EstadoPresenca
  motivo_justificativa: string | null
  trecho_oficial: Trecho
  vereador_id: number | null
  inconsistencia?: string
}

export interface Votacao {
  id: string
  materia: string
  materia_sigla: string
  materia_numero: number | null
  materia_ano: number | null
  categoria: string
  ementa: string
  autor: string
  resultado: 'aprovado' | 'rejeitado' | 'retirado' | 'adiado' | 'nao_informado'
  tipo_votacao: 'nominal' | 'simbolica' | 'nao_informado'
  presidente: string | null
  quorum: number | null
  placar: Record<Voto, number> | null
  placar_painel: { sim: number | null; nao: number | null; abstencao: number | null; total: number | null }
  unanime: boolean
  houve_divergencia: boolean
  votos: { vereador_id: number | null; nome: string; voto: Voto; origem_voto: string }[]
  trecho_oficial: Trecho
  url_ata_pdf: string | null
  url_resultados: string
}

export interface Sessao {
  id: number
  numero: number | null
  titulo: string
  tipo: 'ordinaria' | 'extraordinaria' | 'solene'
  data: string
  hora: string | null
  status: string | null
  url_sessao: string
  url_pauta: string
  url_presenca: string
  url_resultados: string
  url_ata: string
  url_ata_pdf: string | null
  status_leitura: 'estruturado' | 'pdf_texto' | 'pdf_imagem_sem_texto' | 'ata_nao_publicada'
  status_ata: string
  sem_dados_verificaveis: boolean
  alerta_qualidade?: string | null
  resumo_presenca: Record<EstadoPresenca, number>
  presenca: Presenca[]
  votacoes: Votacao[]
}

export interface SessionsFile {
  gerado_em: string
  cobertura: Record<Recorte, Cobertura>
  sessoes: Sessao[]
}
