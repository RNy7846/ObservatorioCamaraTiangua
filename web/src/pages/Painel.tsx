import { useJson } from '@/lib/data'
import type { Summary } from '@/lib/types'
import { useAppState } from '@/lib/app-state'
import { LoadState, SectionHeader } from '@/components/common'
import { HeroKpis } from '@/sections/HeroKpis'
import { MoneySection } from '@/sections/MoneySection'
import { LawsSection } from '@/sections/LawsSection'

export function PainelPage() {
  const s = useJson<Summary>('summary.json')
  const { ano } = useAppState()
  const anoEf = ano ?? s.data?.financeiro.ano_padrao ?? new Date().getFullYear()
  const f = s.data?.financeiro.por_ano[String(anoEf)]

  return (
    <LoadState loading={s.loading} error={s.error} h="h-96">
      {s.data && (
        <>
          <section>
            <SectionHeader n={1} kicker="Painel executivo" title={`A Câmara em ${anoEf}, em quatro números`} />
            <HeroKpis summary={s.data} ano={anoEf} />
          </section>
          {f ? <MoneySection f={f} ano={anoEf} /> : <p className="mt-8 text-ink-2">Sem despesas publicadas para {anoEf}.</p>}
          <LawsSection summary={s.data} ano={anoEf} />
        </>
      )}
    </LoadState>
  )
}
