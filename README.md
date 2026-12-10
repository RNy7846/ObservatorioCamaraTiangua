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

## Publicar na Vercel (alternativa)

Importe o repositório na Vercel e configure:

| Campo | Valor |
| --- | --- |
| Root Directory | `web` |
| Build Command | `npm run build` |
| Output Directory | `dist` |

Não defina `VITE_BASE_PATH`, porque na Vercel o site fica na raiz. Os dados continuam sendo atualizados pelo GitHub
Actions: cada commit de dados gera um novo deploy na Vercel.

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
