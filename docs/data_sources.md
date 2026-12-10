# Fontes de dados — Observatório Legislativo de Tianguá

Inspeção real feita em **09/12/2026** a partir de uma máquina no Brasil, com
User-Agent identificável (`ObservatorioLegislativoTiangua/1.0`) e intervalo
mínimo entre requisições. Amostras reais de cada fonte estão em
`tests/fixtures/` e alimentam os testes unitários.

O portal da Câmara roda a plataforma **SIGL (Intellgest)**. Todas as exportações
seguem o padrão `<rota-da-listagem>/export/?export_parts=1&format=<csv|json|xml|xlsx|odt|rtf|txt>`.

## Comportamentos importantes descobertos

| Comportamento | Impacto no ETL |
|---|---|
| A exportação de despesas **ignora** `competencia_exercicio` e `competencia_mes`: qualquer combinação devolve o mesmo arquivo (MD5 idêntico) com todo o histórico publicado (2023 → out/2026). | Um único download por etapa (`empenhos`, `liquidacoes`, `pagamentos`); o recorte por ano/mês é feito localmente. |
| O nginx responde **HTTP 429** a exportações pesadas (proposições, diárias, sessões) quando chamadas "a frio". Abrindo antes a página da listagem (cookie de sessão + `Referer`), como faz um navegador, a exportação responde 200. | `etl/http.py` visita a listagem antes de exportar e respeita ≥2,5 s entre requisições, com retry exponencial em 429/5xx. |
| As listagens HTML não aceitam tamanho de página (`page_size`, `paginate_by`, `per_page` são ignorados) — sempre 7–10 itens por página. | IDs internos (para links diretos) ficam em cache incremental em `etl/cache/`; cada execução percorre só as páginas novas. |
| Exportações não trazem o ID interno dos registros (necessário para o link "ver mais"). | Links diretos vêm do cache de IDs; quando ausente, o link aponta para a consulta oficial filtrada por número/ano. |
| Valores numéricos nas exportações usam **ponto decimal sem separador de milhar** (`246913.33`); a interface HTML usa BRL (`1.200,00`). | `etl/normalize.py::parse_brl` aceita os dois formatos e converte para centavos inteiros. |

## 1. Despesas (execução orçamentária)

- URL: `https://camaratiangua.ce.gov.br/transparencia/transparencia/imap-despesa/export/?tab=<empenhos|liquidacoes|pagamentos>&export_parts=1&format=csv`
- Status: **200**, `text/csv`, UTF-8, separador `;`, fim de linha CRLF. `format=json` também funciona (lista de objetos com as mesmas chaves).
- Tamanho: ~485 KB (pagamentos, 1.255 linhas), ~317 KB (empenhos, 930), ~481 KB (liquidações, 1.250).
- A página HTML da listagem (`.../imap-despesa/`) responde 404; apenas a exportação está exposta.

| Coluna | Exemplo | Observação |
|---|---|---|
| Data de Publicação | `2026-10-20` | ISO `YYYY-MM-DD` |
| Data | `2026-10-20` | data do documento |
| Etapa | `PAG` / `LIQ` / `EMP` | |
| Número | `20100006` | número do documento |
| Processo Administrativo | `02010001` | |
| Processo Licitatório | `` | frequentemente vazio |
| Unidade Orçamentária | `429586001` | |
| Função | `01 - Legislativa` | |
| Sub-Função | `031 - Ação Legislativa` | |
| Natureza/Elemento | `3.3.90.14.00 - Diárias - civil` | às vezes publicado sem código (`Diárias - civil`) |
| Fonte de Recurso | `1500000000 - Recursos não vinculados de impostos` | |
| Credor | `INSTITUTO NACIONAL DO SEGURO SOCIAL` | vazio em folha de pagamento |
| CPF/CNPJ | `29979036000140` / `XXX485773XX` / `Outrosnãoseaplica` | CNPJ completo (14 díg.), CPF **já mascarado** pela Câmara (11 car.), ou texto |
| Objeto/Ementa | texto livre | |
| Valor (R$) | `246913.33` | ponto decimal |

## 2. Contratos

- URL: `https://camaratiangua.ce.gov.br/transparencia/transparencia-administrativa/contratos/export/?export_parts=1&format=json` (CSV/XML/XLSX também disponíveis)
- Status: **200**; 212 contratos (2017–2026). CSV UTF-8 `;`.
- Link de detalhe: `/transparencia/transparencia-administrativa/contratos/<id>/resumo/` — o `<id>` só aparece na listagem HTML paginada (7 por página, 31 páginas).

Colunas: `Número`, `Licitação` (id interno), `Nº do processo administrativo`, `Nº do certame da licitação`,
`Data do contrato`, `Início da vigência`, `Fim da vigência` (ISO), `Contratado` (id interno), `Objeto`,
`Valor original`, `Valor atualizado` (ponto decimal), `Quantidade de aditivos`, `Nome do contratado`,
`Documento do contratado` (CNPJ formatado `49.410.635/0001-56`), `Nº da licitação`, `Modalidade da licitação`.

## 3. Coletânea de Leis (normas jurídicas)

- Botão "Exportar JSON": `https://camaratiangua.ce.gov.br/institucional/legislacao/export/?export_parts=1&format=json`
  (aceita filtro `&ano=2026`, que **é** respeitado: 147 registros em 2026, 2.406 no total).
- Campos: `Número`, `Ano`, `Data` (ISO), `Tipo` (código), `Ementa`, `Esfera da Federação`, `URL externa`.
- Códigos de `Tipo` (do `<select name="tipo">` da página): 1 Lei, 2 Lei Complementar, 3 Decreto Legislativo,
  4 Decreto, 5 Lei Orgânica, 6 Resolução, 7 Regimento Interno, 8 Medida Provisória, 9 Decreto Lei, 10 Lei Delegada,
  11 Emenda Constitucional, 12 Constituição Estadual, 13 Constituição Federal, 14 Emenda à Lei Orgânica,
  16 Emenda Constitucional de Revisão, 17 Instrução Normativa, 18 Legislação COVID-19, 19 Portaria.
- Detalhe: `/atividade-legislativa/materias-legislativas/norma-juridica/<id>/detalhe/` (traz PDF da certidão de publicação no S3).

## 4. Parlamentares

- Lista: `https://camaratiangua.ce.gov.br/parlamentares/` — cada card é `div.parlamentar-item[data-filter-value=<legislatura>]`
  com `a[href=/parlamentares/<id>/perfil/]`, `img` (foto no S3), `h3` (nome parlamentar) e `p` (partido).
  Legislaturas: `3` = 3ª (2025–2028, atual), `1` = 2ª (2021–2024), `2` = 1ª (2017–2020). **17 vereadores** na atual.
- Perfil: `/parlamentares/<id>/perfil/` — contém **"Nome Civil"** (usado para cruzar diárias) e e-mail institucional.
- Matérias do perfil (`/parlamentares/<id>/materias/`) são carregadas por JS a partir de
  `/api/parlamentares/<id>/perfil/materias/data-graph/?legislatura=3&page=N` (HTML com ementas truncadas).
  O ETL usa a exportação completa de proposições (abaixo), que traz ementa integral e autor principal.
- Mesa Diretora: `/parlamentares/mesa-diretora/` (2026: Presidente DR. ELVES LIMA; Vice NADIR NUNES; 1ª Sec. KEILA ARAGÃO; 2º Sec. CLÉBER DO ADAUTIM).

## 5. Proposições (matérias legislativas)

- URL: `https://camaratiangua.ce.gov.br/atividade-legislativa/proposicoes/proposicoes/export/?legislatura=3&export_parts=1&format=json`
  — **exige visitar antes** `/atividade-legislativa/proposicoes/proposicoes/?legislatura=3` (senão HTTP 429).
- 1.629 proposições na 3ª Legislatura (jan/2025 → dez/2026).
- Campos: `Tipo`, `Tipo de classificação` (ex.: `Moção de Pesar`, `Título de Cidadão`, `Denominação de logradouros públicos`),
  `Número`, `Ano`, `Número do protocolo`, `Data da apresentação` (ISO), `Tipo de apresentação`, `Apelido`,
  `Em tramitação?` (`True`/`False`), `Ementa`, `Indexação`, `Justificativa`, `Resultado` (sempre vazio na amostra),
  `Processo Legislativo`, `Link do audio`, `Autor principal` (nome parlamentar, igual ao da lista de vereadores).
- Distribuição real: 1.041 Indicações, 265 PLOs, 156 Moções, 140 PDLs, 16 Projetos de Resolução e **apenas 1 Requerimento** —
  a Câmara praticamente não registra requerimentos no sistema.
- Detalhe: `/atividade-legislativa/materias-legislativas/materia-legislativa/<id>/detalhe/` (id via listagem HTML, 10/página).

## 6. Diárias

- URL: `https://camaratiangua.ce.gov.br/transparencia/transparencia-administrativa/diarias/export/?export_parts=1&format=json` (exige visita prévia à listagem).
- 829 registros. Campos: `data`, `Número`, `Beneficiário/Motivo` (nome civil), `Valor` (`600.0`), `Motivo do afastamento`,
  `Cidade de destino`, `Cargo/Função` (`Vereador(a)`, `Presidente`, `Vice-Presidente`, `Primeiro(a) Secretário(a)`, `Motorista`...),
  `Quantidade de diárias`, `Início do afastamento`, `Fim do afastamento`.
- Cruzamento com vereador: **somente** por igualdade exata do nome civil normalizado (sem acento/caixa) com o "Nome Civil"
  do perfil oficial ou com um alias auditável em `etl/councilor_aliases.py`, e cargo de vereador/Mesa. Sem match inequívoco → `null`.

## 7. Sessões plenárias, presença e votações

- Lista: `/atividade-legislativa/sessoes/` (154 sessões desde 03/02/2021; 7 por página). Exportação JSON
  (`.../sessoes/export/?export_parts=1&format=json`) traz `Número`, `Sessão legislativa`, `Tipo` (1 Ordinária, 2 Extraordinária),
  `Legislatura`, `Data inicio`, `Hora inicio`, `Situação` — **sem id**; o id vem da listagem HTML (`/sessoes/<id>/resumo/`).
- Por sessão:
  - `/sessoes/<id>/parlamentares/presenca/` — **presença estruturada** (painel eletrônico): tabela "PARLAMENTARES PRESENTES NO EXPEDIENTE"
    com ícone por vereador: `fa-circle-check` = presente; `fa-user-xmark` + texto `Sem justificativa` = ausência não justificada;
    `fa-user-xmark` + outro texto = ausência com justificativa (o texto é o motivo); `fa-user-clock` + `Afastado` = licença/afastamento.
  - `/sessoes/<id>/resultados/` — **votações estruturadas**: `article.votacao-card` com matéria, autor, ementa, quem presidiu,
    tipo de votação (`Nominal`/`Simbólica`), quórum e placar (`Sim`/`Não`/`Abstenção`/`Total`), resultado
    (`Proposição Aprovada`/`Rejeitada`) e tabela `votos-table` com o voto de cada vereador (`SIM`, `NÃO`, `ABSTENÇÃO`, `AUSENTE`, `NÃO VOTOU`).
  - `/sessoes/<id>/ata/` — link "Baixar PDF" para o S3 (`.../atasessao/<n>/ata/<arquivo>.pdf`) ou o texto `Ata não publicada`.
- Exportação de votos por período: `/atividade-legislativa/sessoes/votacoes/xlsx/?data_inicio=YYYY-MM-DD&data_fim=YYYY-MM-DD`
  (uma planilha por sessão, nome `Sessão <id>`). Em 2026: 401 votações, **todas nominais**; votos: 5.770 SIM, 350 NÃO VOTOU,
  210 ABSTENÇÃO, 163 AUSENTE, 19 NÃO.
- **Atas em PDF**: a amostra (sessão 175, 14 páginas, 11 MB) tem **camada de texto pesquisável** (pdfplumber). A ata cita os
  vereadores pelo **nome civil** ("Estiveram presentes os parlamentares Aloísio Alberto De Sá Fernandes, ..."), não pelo nome
  parlamentar, e registra o placar por extenso ("recebendo dezesseis votos favoráveis, nenhum voto desfavorável e nenhuma
  abstenção - Proposição Aprovada"). Sessões recentes aparecem como "Ata não publicada".
- **Como a Câmara registra votações**: o painel eletrônico registra votações **nominais** com voto individual. O presidente
  da sessão aparece como `NÃO VOTOU` (só vota em empate). Não foi encontrada votação simbólica no período, mas o ETL trata o caso.

### Regras do ETL de sessões (segurança jurídica)

1. Fonte primária: painel estruturado (presença + resultados). `status_leitura = "estruturado"`.
2. Sem painel: ata em PDF com texto → `pdf_texto` (presentes = nomes civis citados na frase "Estiveram presentes...";
   quem não é citado vira `nao_consta`, **nunca** ausente). PDF sem texto → `pdf_imagem_sem_texto`; sem ata → `ata_nao_publicada`.
   Nesses dois casos a sessão é `sem_dados_verificaveis` e sai do denominador da taxa de presença.
3. Votos individuais só de votação nominal explícita (`origem_voto: "nominal_explicita"`) ou de ata com a expressão literal
   "por unanimidade" e lista de presentes verificada (`origem_voto: "unanimidade_em_ata"`). "Aprovado por maioria" não gera votos.
4. Consistência presença × voto (`checar_consistencia`, aplicada também às sessões reaproveitadas do snapshot): quem registrou
   voto nominal explícito estava no plenário. Se o painel de presença o marca ausente, o registro vira `nao_consta` com
   o campo `inconsistencia` e não conta como falta. Se o painel não tem nenhum presente mas há votação nominal, a sessão
   inteira vira `sem_dados_verificaveis` (`alerta_qualidade` explica o motivo). Caso real: sessão 167 (29/12/2025), em
   que o painel marca os 17 vereadores como "Sem justificativa", mas 12 votaram "Sim" no PLO 170/2025
   (fixtures `sessao_167_*.html`).
5. Até 09/12/2026 não foi encontrada nenhuma ausência justificada real no painel (todas as ausências trazem
   "Sem justificativa" ou "Afastado"). O teste de ausência justificada usa o HTML real com o texto do motivo trocado.

## 8. TCE-CE — API de Dados Abertos (conferência contábil)

- Base: `https://api.tce.ce.gov.br/index.php/sim/1_0/` (documentação em `/index.php/doc`). A raiz `/sim/1_0/` responde 404 — é esperado.
- Tianguá: `codigo_municipio=169` (IBGE 2313401). Câmara: `codigo_orgao=01` ("Camara Municipal de Tiangua", CNPJ 06.577.530/0001-83).
- `notas_empenhos.json?codigo_municipio=169&exercicio_orcamento=202600&codigo_orgao=01&data_referencia_empenho=YYYYMM` → 200 JSON
  (`rsp._content[]`, `valor_empenhado` com 4 casas). **Atenção LGPD**: a API devolve CPF completo de gestores e credores
  (`cd_cpf_gestor`, `numero_documento_negociante`). O ETL usa apenas contagens e somas mensais para conferência e **não publica** nenhum documento.

## 9. População (IBGE)

Consultada na API oficial `servicodados.ibge.gov.br` (agregados 4709 e 6579, localidade 2313401):
Censo 2022 = **81.506**; estimativas: 2024 = 86.137, 2025 = 86.968, 2026 = 87.757. Constantes em `etl/config.py`.
