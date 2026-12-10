/* Instalação como aplicativo (PWA).
 *
 * Chrome, Edge e Samsung Internet disparam `beforeinstallprompt` quando o site é instalável: guardamos o
 * evento para abrir o diálogo nativo pelo nosso botão. Safari no iPhone/iPad não tem esse evento; lá a
 * instalação é manual (Compartilhar › Adicionar à Tela de Início), então mostramos as instruções.
 */
import { useSyncExternalStore } from 'react'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export type ModoInstalacao = 'nativo' | 'ios' | null

const CHAVE_DISPENSA = 'obs-install-dispensado'
const DIAS_SILENCIO = 14

let promptGuardado: BeforeInstallPromptEvent | null = null
let instalado = false
const ouvintes = new Set<() => void>()
const avisar = () => ouvintes.forEach((f) => f())

function rodandoComoApp() {
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  )
}

function ehIOS() {
  const ua = navigator.userAgent
  // iPadOS se apresenta como Mac; o toque denuncia
  return /iphone|ipad|ipod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)
}

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    promptGuardado = e as BeforeInstallPromptEvent
    avisar()
  })
  window.addEventListener('appinstalled', () => {
    instalado = true
    promptGuardado = null
    avisar()
  })
}

function modoAtual(): ModoInstalacao {
  if (instalado || rodandoComoApp()) return null
  if (promptGuardado) return 'nativo'
  if (ehIOS()) return 'ios'
  return null
}

function assinar(f: () => void) {
  ouvintes.add(f)
  return () => ouvintes.delete(f)
}

/** Como o site pode ser instalado neste navegador agora (null = já instalado ou não suportado). */
export function useModoInstalacao(): ModoInstalacao {
  return useSyncExternalStore(assinar, modoAtual, () => null)
}

/** Abre o diálogo nativo de instalação. Devolve true se a pessoa aceitou. */
export async function instalar(): Promise<boolean> {
  const evento = promptGuardado
  if (!evento) return false
  await evento.prompt()
  const { outcome } = await evento.userChoice
  promptGuardado = null // o evento só pode ser usado uma vez
  avisar()
  return outcome === 'accepted'
}

export function dispensadoRecentemente(): boolean {
  try {
    const t = Number(localStorage.getItem(CHAVE_DISPENSA) || 0)
    return Date.now() - t < DIAS_SILENCIO * 86_400_000
  } catch {
    return false
  }
}

export function registrarDispensa() {
  try {
    localStorage.setItem(CHAVE_DISPENSA, String(Date.now()))
  } catch {
    /* modo privado: só não lembra */
  }
}

/** Registra o service worker (apenas no build de produção, para não atrapalhar o modo de desenvolvimento). */
export function registrarServiceWorker() {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`, { scope: import.meta.env.BASE_URL }).catch((e) => {
      console.warn('Service worker não registrado:', e)
    })
  })
}
