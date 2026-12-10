import { useState } from 'react'
import { Download, Share, SquarePlus, X } from 'lucide-react'
import { Button, Dialog, DialogContent, DialogTrigger } from '@/components/ui'
import { dispensadoRecentemente, instalar, registrarDispensa, useModoInstalacao } from '@/lib/install'

const ICONE = `${import.meta.env.BASE_URL}icons/icon-192.png`

function PassosIOS() {
  const icone = 'mx-0.5 inline h-4 w-4 align-[-3px] text-ink'
  return (
    <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-ink-2 marker:font-semibold marker:text-ink">
      <li>
        Toque em <Share className={icone} aria-hidden /> <strong className="text-ink">Compartilhar</strong> na barra do
        Safari.
      </li>
      <li>
        Escolha <SquarePlus className={icone} aria-hidden /> <strong className="text-ink">Adicionar à Tela de Início</strong>.
      </li>
    </ol>
  )
}

/** Aviso que aparece ao entrar no site oferecendo instalar o aplicativo. */
export function InstallBanner() {
  const modo = useModoInstalacao()
  const [fechado, setFechado] = useState(dispensadoRecentemente)
  if (!modo || fechado) return null

  const fechar = () => {
    registrarDispensa()
    setFechado(true)
  }

  return (
    <div
      role="dialog"
      aria-labelledby="install-titulo"
      className="fixed inset-x-3 bottom-3 z-40 rounded-xl border border-rule bg-surface p-4 shadow-lg sm:left-auto sm:right-4 sm:bottom-4 sm:w-[24rem]"
    >
      <div className="flex items-start gap-3">
        <img src={ICONE} alt="" className="h-11 w-11 shrink-0 rounded-lg" />
        <div className="min-w-0 flex-1">
          <p id="install-titulo" className="font-semibold text-ink">
            Instale o Observatório como aplicativo
          </p>
          <p className="mt-0.5 text-sm text-ink-2">
            Abra direto da tela inicial e consulte os últimos dados baixados mesmo sem internet. Grátis, sem cadastro.
          </p>
          {modo === 'ios' && <PassosIOS />}
        </div>
        <button onClick={fechar} className="-mr-1 -mt-1 cursor-pointer rounded p-1 text-ink-3 hover:text-ink" aria-label="Fechar aviso">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="mt-3 flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={fechar}>
          {modo === 'ios' ? 'Entendi' : 'Agora não'}
        </Button>
        {modo === 'nativo' && (
          <Button
            size="sm"
            onClick={async () => {
              const aceitou = await instalar()
              if (!aceitou) fechar()
            }}
          >
            <Download className="h-4 w-4" aria-hidden /> Instalar
          </Button>
        )}
      </div>
    </div>
  )
}

/** Botão permanente na barra de status, para quem fechou o aviso. */
export function InstallButton() {
  const modo = useModoInstalacao()
  if (!modo) return null
  const rotulo = (
    <>
      <Download className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">Instalar app</span>
    </>
  )
  if (modo === 'nativo') {
    return (
      <Button variant="outline" size="sm" onClick={() => void instalar()} aria-label="Instalar aplicativo">
        {rotulo}
      </Button>
    )
  }
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" aria-label="Como instalar o aplicativo">
          {rotulo}
        </Button>
      </DialogTrigger>
      <DialogContent title="Instalar no iPhone ou iPad">
        <p className="text-sm text-ink-2">No Safari:</p>
        <PassosIOS />
      </DialogContent>
    </Dialog>
  )
}
