# Observatório Legislativo de Tianguá

Portal cívico estático e gratuito sobre a **Câmara Municipal de Tianguá (CE)**: quanto ela gasta, o que aprova,
como cada vereador atua e como vota no plenário. Os dados são coletados todos os dias, de forma automática, do
portal oficial da Câmara (sistema SIGL) e conferidos com a API de dados abertos do TCE-CE. Cada registro traz o link
do documento oficial de origem.

- `etl/` — coleta e normalização em Python 3.11 (httpx, pydantic, BeautifulSoup, pdfplumber).
- `web/` — site em Vite + React + TypeScript + Tailwind, com componentes no padrão shadcn/ui, ECharts e TanStack Table.
- `web/public/data/*.json` — dados publicados, gerados pelo ETL e versionados no repositório.
- `docs/data_sources.md` — endpoints reais, esquemas, limitações das fontes e regras de classificação.
- `tests/` — testes do ETL com amostras reais em `tests/fixtures/`.

**Serra da Ibiapaba:** a página "Serra da Ibiapaba" compara a despesa das 9 Câmaras Municipais da Região de
Planejamento (Carnaubal, Croatá, Guaraciaba do Norte, Ibiapina, Ipu, São Benedito, Tianguá, Ubajara e Viçosa do Ceará —
LC estadual nº 154/2015): valor pago, custo por habitante, variação, categorias e maiores credores, com dados da API de
dados abertos do TCE-CE coletados por `etl/ceara.py`. A carga (~620 consultas a uma API lenta) é incremental: cada
execução diária coleta por até 60 minutos e continua de onde parou. O recorte fica em `REGIAO_IBGE` (`etl/ceara.py`).

**Compras com preço fora do padrão:** `etl/precos.py` baixa os itens das notas fiscais (descrição, quantidade, preço
unitário) dos 9 municípios e compara o preço pago por cada Câmara com o que outros órgãos da região pagaram pelo mesmo
item. Sinaliza o que custou 2× ou mais a mediana de ao menos 3 notas, com diferença de pelo menos R$ 100, e lista os
maiores preços unitários. Roda sozinho no workflow diário (`python -m etl.precos --minutos 25`).

## Publicar no GitHub Pages (uma vez)

1. Envie este repositório ao GitHub, na branch `main`.
2. Abra **Settings › Pages › Build and deployment › Source** e escolha **GitHub Actions**.
3. Abra **Actions › "Sincronizar dados e publicar" › Run workflow**, marque `only_connectivity_check = true` e execute.

O passo 3 só testa se o runner do GitHub alcança as fontes; não roda o ETL nem publica nada. Se a tabela mostrar
`OK`, rode de novo sem marcar a opção. Depois disso o fluxo roda sozinho todo dia às 06:00 (Fortaleza) e a cada push
em `etl/**` ou `web/**`. O site fica em `https://<usuário>.github.io/<repositório>/`.

> Se a Câmara bloquear os IPs do GitHub (aparece `403`, `TIMEOUT` ou `HTML de desafio` na tabela), o pipeline **não
> aborta**: os JSONs válidos anteriores são mantidos e um alerta aparece no selo de integridade do site.

## Rodar localmente

```bash
# 1) ETL (Python 3.11+)
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r etl/requirements.txt
python -m etl.check_connectivity                        # diagnóstico das fontes (opcional)
python -m etl.run                                       # coleta real (~15–25 min na 1ª vez; depois é incremental)
python -m pytest -q                                     # testes

# 2) Site (Node 20+)
cd web
npm ci
npm run dev                                             # http://localhost:5173
npm run build                                           # gera web/dist
```

Opções úteis do ETL:

- `python -m etl.run --skip-tce` pula a conferência com o TCE-CE.
- `python -m etl.run --only despesas contratos` roda só as fontes indicadas.
- `OBS_MAX_ATAS=30` muda quantos PDFs de ata novos são baixados por execução (padrão: 10).

### Coleta das Câmaras da Serra da Ibiapaba

```bash
python -m etl.ceara --minutos 60              # coleta incremental por até 60 min (3 consultas em paralelo)
python -m etl.ceara --municipios 169 172      # só alguns municípios (código TCE ou IBGE)
python -m etl.ceara --so-indice               # recalcula resumos e índice sem consultar a API
```

No GitHub Actions, a execução agendada coleta por 60 minutos; a manual aceita `ceara_minutos`; um push de código coleta
só 15 minutos. Variáveis: `OBS_CE_MINUTOS`, `OBS_CE_PARALELO` (padrão 3) e `OBS_MIN_INTERVAL_TCE` (padrão 1 s, nunca menos).

## Publicar na Vercel (alternativa)

Importe o repositório na Vercel e configure:

| Campo | Valor |
| --- | --- |
| Root Directory | `web` |
| Build Command | `npm run build` |
| Output Directory | `dist` |

Não defina `VITE_BASE_PATH`, porque na Vercel o site fica na raiz. Os dados continuam sendo atualizados pelo GitHub
Actions: cada commit de dados gera um novo deploy na Vercel.

## Aplicativo instalável (PWA)

O site também é um aplicativo: ao entrar, quem usa Chrome, Edge ou Samsung Internet (Android, Windows, macOS,
Linux) vê o aviso **Instalar**; no iPhone/iPad o aviso explica o caminho do Safari (Compartilhar › Adicionar à
Tela de Início). Fechado o aviso, ele volta só depois de 14 dias, e o botão **Instalar app** fica na barra do topo.

- `web/public/manifest.webmanifest` e `web/public/icons/` — nome, cores e ícones do app.
- `web/public/sw.js` — service worker: dados e página inicial sempre da rede quando há conexão; sem conexão,
  abre com os últimos dados baixados. Só é registrado no build de produção (`npm run build` / `npm run preview`).
- `web/src/lib/install.ts` e `web/src/components/InstallPrompt.tsx` — aviso e botão de instalação.

A instalação exige HTTPS, o que GitHub Pages e Vercel já fornecem.

## Regras editoriais e de privacidade

- **Sem dados inventados.** Se uma fonte falhar, o JSON anterior válido é mantido e a falha aparece em `metadata.json`.
- **LGPD.** CPF e CNPJ aparecem como o portal da Câmara os publica (CPF mascarado). Da API do TCE-CE, que expõe CPFs
  completos, usamos apenas somas e contagens.
- **Presença.** Uma sessão cuja ata é escaneada sem texto, ou que não tem ata publicada nem painel eletrônico, não gera
  falta para ninguém. Ela fica marcada como `sem_dados_verificaveis` e sai do denominador.
- **Votos.** Só aparecem votos individuais publicados no painel nominal. Em votação simbólica, o "sim" de cada presente
  só é derivado quando a ata diz literalmente "por unanimidade" (`origem_voto: "unanimidade_em_ata"`).
- **Classificação** de despesas, de leis (substantiva × simbólica) e de temas é feita por regras auditáveis em
  `etl/mappings.py`. A conciliação de nomes de vereadores usa `etl/councilor_aliases.py`.
