/* Service worker do Observatório (app instalável + leitura offline).
 *
 * - Dados (data/*.json): rede primeiro, para nunca mostrar números velhos quando há conexão;
 *   sem conexão, usa a última cópia baixada.
 * - Página inicial: também rede primeiro, para uma versão nova aparecer assim que publicada.
 * - Demais arquivos do app: devolve a cópia guardada na hora e atualiza em segundo plano.
 *   Os arquivos do Vite têm hash no nome, então uma versão nova nunca reaproveita um arquivo antigo.
 * Caminhos relativos ao escopo: funciona em / (Vercel) e em /<repo>/ (GitHub Pages).
 */
const VERSAO = 'v1'
const CACHE_APP = `obs-app-${VERSAO}`
const CACHE_DADOS = `obs-dados-${VERSAO}`
const ESCOPO = new URL(self.registration.scope)
const ESSENCIAIS = ['./', 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE_APP)
      .then((c) => c.addAll(ESSENCIAIS.map((p) => new URL(p, ESCOPO).href)))
      .then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((nomes) => Promise.all(nomes.filter((n) => n.startsWith('obs-') && n !== CACHE_APP && n !== CACHE_DADOS).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== ESCOPO.origin || !url.pathname.startsWith(ESCOPO.pathname)) return // fotos e links externos: direto na rede

  if (url.pathname.startsWith(new URL('data/', ESCOPO).pathname)) {
    event.respondWith(redePrimeiro(req, CACHE_DADOS, req.url))
  } else if (req.mode === 'navigate') {
    // HashRouter: toda navegação é a página inicial
    event.respondWith(redePrimeiro(req, CACHE_APP, new URL('./', ESCOPO).href))
  } else {
    event.respondWith(guardadoEAtualiza(req, event))
  }
})

async function redePrimeiro(req, nomeCache, chave) {
  const cache = await caches.open(nomeCache)
  try {
    const resp = await fetch(req)
    if (resp.ok) await cache.put(chave, resp.clone())
    return resp
  } catch (erro) {
    const guardado = await cache.match(chave)
    if (guardado) return guardado
    throw erro
  }
}

async function guardadoEAtualiza(req, event) {
  const cache = await caches.open(CACHE_APP)
  const guardado = await cache.match(req)
  const rede = fetch(req)
    .then((resp) => {
      if (resp.ok && resp.type === 'basic') {
        cache.put(req, resp.clone()).then(() => descartarVersoesAntigas(cache, req.url))
      }
      return resp
    })
    .catch(() => undefined)
  if (guardado) {
    event.waitUntil(rede)
    return guardado
  }
  const resp = await rede
  return resp ?? Response.error()
}

// assets/index-AbC123.js substitui assets/index-XyZ789.js: guarda só a versão mais recente de cada arquivo
async function descartarVersoesAntigas(cache, urlNova) {
  const m = new URL(urlNova).pathname.match(/^(.*\/assets\/.+)-[\w-]{6,}(\.\w+)$/)
  if (!m) return
  const [, base, ext] = m
  for (const req of await cache.keys()) {
    const caminho = new URL(req.url).pathname
    if (req.url !== urlNova && caminho.startsWith(base + '-') && caminho.endsWith(ext) && !caminho.slice(base.length + 1).includes('/')) {
      await cache.delete(req)
    }
  }
}
