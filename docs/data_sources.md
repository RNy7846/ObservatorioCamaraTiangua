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

## 10. As Câmaras da Serra da Ibiapaba (API do TCE-CE) — `etl/ceara.py`

**Recorte:** os 9 municípios da Região de Planejamento Serra da Ibiapaba (Lei Complementar estadual nº 154/2015,
IPECE): Carnaubal, Croatá, Guaraciaba do Norte, Ibiapina, Ipu, São Benedito, Tianguá, Ubajara e Viçosa do Ceará. A API
e o ETL servem para qualquer um dos 184 municípios; o recorte é a constante `REGIAO_IBGE`.

Descoberta feita em 10/12/2026 com requisições reais (amostras em `tests/fixtures/tce/`).

- **Municípios:** `municipios.json` devolve os **184** municípios com `codigo_municipio` (código SIM) e `geoibgeId`.
- **Órgão da Câmara:** `orgaos.json?codigo_municipio=…&exercicio_orcamento=AAAA00`. Em Tianguá (169), Fortaleza (057) e
  Abaiara (002) a Câmara é o órgão `01`, mas o ETL não presume: procura o órgão cujo nome contém "CÂMARA" e só então
  consulta as despesas.
- **Balancete:** `balancete_despesa_orcamentaria.json?codigo_municipio&exercicio_orcamento&codigo_orgao&data_referencia=AAAAMM`.
  Uma linha por unidade × elemento × fonte, com valores **no mês** e **acumulados até o mês** (empenhado, anulações,
  liquidado, estornos, pago, estornos de pagamento), em texto com 4 casas. O acumulado permite calcular o total do ano
  com um único balancete.
- **Empenhos:** `notas_empenhos.json` (mesmos filtros + `data_referencia_empenho`) traz o credor
  (`nome_negociante`, `numero_documento_negociante`, `codigo_tipo_negociante`), o elemento e o histórico.
- **Pagamentos:** `notas_pagamentos.json` (`data_referencia`) traz cada nota ligada ao empenho
  (`data_emissao_empenho` + `numero_empenho`), sem o credor: o credor vem da junção com o empenho.
- **Conferência:** em set/2026, a soma do balancete e a soma das notas de pagamento coincidem ao centavo em Abaiara
  (R$ 249.953,90), Tianguá (R$ 943.768,53) e Fortaleza (R$ 29.506.828,12).
- **Latência:** de 2 a 18 s por resposta (picos de 46 s), com HTTP 500 ocasional que some na nova tentativa. A carga
  (9 Câmaras × 2 exercícios × 3 métodos ≈ 620 consultas) leva perto de uma hora, por isso a coleta é uma fila
  incremental com orçamento de tempo (ver abaixo).
- **LGPD:** a API devolve CPF completo de credores pessoa física, do ordenador da despesa (`cd_cpf_gestor`), do gestor
  do contrato e do pagador, além de endereço e telefone do credor. O ETL guarda apenas nome do credor e documento
  mascarado (`***.456.789-**`); CNPJ fica inteiro. Nas amostras de teste, CPFs foram trocados por números fictícios e
  endereços/telefones removidos.
- **Contratos:** `contratos.json` não informa o órgão contratante, então não dá para separar os da Câmara dos da
  Prefeitura. Ficam fora desta etapa.
- **Divergência com o portal de Tianguá:** em set/2026 o TCE registra R$ 943.768,53 pagos pela Câmara (mês de
  referência do SIM); o portal da Câmara lista R$ 474.790,73 em pagamentos com data em setembro. São recortes diferentes
  (referência contábil × data do pagamento); por isso a página de Tianguá e o comparativo estadual não são somados.

### Fila de coleta

1. Primeiro o que nunca foi consultado, depois o que precisa ser rechecado.
2. Ordem: órgão → balancete → empenhos → pagamentos; exercício atual antes do anterior; mês mais recente primeiro;
   rodízio entre municípios (todas as Câmaras recebem o mês X antes de qualquer uma receber o X-1). Tianguá, a Câmara principal do portal, fura a fila do que nunca foi consultado; rechecagens seguem o rodízio normal.
3. Rechecagem: mês recente (até 3 meses) com dados a cada 7 dias; mês recente ainda vazio a cada 3 dias (a Câmara pode
   não ter enviado); meses antigos a cada 45 dias; órgão a cada 90 dias.
4. Até 3 consultas simultâneas, com início de cada requisição espaçado em ≥ 1 s (limite de 1 req/s). Cada resposta é
   gravada na hora no arquivo do município, então um cancelamento não perde o que foi baixado. Falha de rede nunca apaga
   dado anterior; 8 falhas seguidas encerram a execução guardando o progresso.
5. Arquivos: `web/public/data/ce/municipios.json` (lista + população IBGE), `ce/m/<ibge>.json` (estado da coleta, dados
   por mês e resumo) e `ce/index.json` (resumo das 9 para o comparativo).

### Comparação justa entre Câmaras

As Câmaras enviam o SIM em ritmos diferentes. O comparativo usa um **mês de corte comum**: o último mês já enviado por
ao menos 80% das Câmaras com dados no ano. O valor de cada uma é o **pago acumulado até o corte**, lido do balancete
daquele mês; quem ainda não chegou ao corte fica fora do ranking. Custo por habitante usa a estimativa mais recente do
IBGE (agregado 6579). As categorias seguem `etl/mappings.py`, só pelo elemento de despesa (o balancete não tem histórico
para as regras de palavra-chave).

## 11. Compras com preço fora do padrão (itens de nota fiscal) — `etl/precos.py`

Descoberta feita em 10/12/2026 com requisições reais (amostra em `tests/fixtures/tce/itens_notas_fiscais_2026_amostra.json`).

- **Fonte:** `itens_notas_fiscais.json?codigo_municipio&exercicio_orcamento=AAAA00&data_liquidacao=AAAAMMDD_AAAAMMDD`.
  Cada item de cada nota fiscal que comprova uma despesa liquidada: descrição, unidade, quantidade, valor unitário e
  total, com o número e a data do empenho (o que liga o item ao credor coletado na seção 10). O campo `codigo_ncm`
  consta da documentação, mas veio vazio nas respostas de 2026.
- **Volume:** o município inteiro num ano tem ~10 mil itens (5 MB); para alguns municípios a API responde HTTP 500 a
  essa consulta, por isso a coleta é por **mês de liquidação** (~1 MB, 1–3 s). 9 municípios × 23 meses ≈ 207 consultas.
- **Cache:** só itens de mercadoria (tipo `M`), compactados em `etl/cache/precos/<tce>_<AAAAMM>.json.gz`; serviços
  (`S`: telefonia, locação, "MÊS") não têm preço comparável e ficam de fora. Mesma fila e regras de rechecagem da seção 10.
- **Referência de preço:** o mesmo item — descrição normalizada (maiúsculas, sem acento, pontuação e palavras vazias;
  números e códigos de modelo ficam) e mesma unidade — comprado por **outros órgãos** dos 9 municípios: outras Câmaras,
  Prefeituras, fundos e secretarias, que compram os mesmos produtos em volume. As compras da própria Câmara ficam fora
  da referência, para que compras repetidas a preço alto não puxem a mediana.
- **Critério de sinalização (fixo):** preço unitário ≥ **2×** a mediana de pelo menos **3 notas fiscais** de outros
  órgãos **e** diferença paga a mais ≥ **R$ 100** na nota. Ordenado pela diferença em reais.
- **Maiores preços unitários:** os 15 itens mais caros de cada Câmara, com a referência quando existe. Cobre o item caro
  sem compra comparável, que o critério acima não alcança.
- **Limites:** descrição igual não garante produto igual (embalagem de 4 ou 12 rolos, marca, especificação); frete e
  urgência também mudam preço. O site apresenta os casos como pontos para conferir, com as compras usadas na comparação,
  nunca como irregularidade. Notas de serviço e despesas sem nota fiscal (folha, diárias) não entram.
