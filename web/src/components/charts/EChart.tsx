import { useEffect, useRef } from 'react'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, TreemapChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkPointComponent,
  MarkLineComponent,
  AriaComponent,
} from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import type { EChartsCoreOption } from 'echarts/core'
import { useAppState, cssVar } from '@/lib/app-state'

echarts.use([BarChart, LineChart, TreemapChart, GridComponent, TooltipComponent, LegendComponent, MarkPointComponent, MarkLineComponent, AriaComponent, SVGRenderer])

export interface Tokens {
  ink: string
  ink2: string
  ink3: string
  grid: string
  axis: string
  surface: string
  series: string[]
  substantiva: string
  simbolica: string
  serious: string
}

export function readTokens(): Tokens {
  return {
    ink: cssVar('--ink'),
    ink2: cssVar('--ink-2'),
    ink3: cssVar('--ink-3'),
    grid: cssVar('--grid'),
    axis: cssVar('--axis'),
    surface: cssVar('--surface'),
    series: ['--s1', '--s2', '--s3', '--s4', '--s5', '--s6', '--s7', '--s8'].map(cssVar),
    substantiva: cssVar('--substantiva'),
    simbolica: cssVar('--simbolica'),
    serious: cssVar('--serious'),
  }
}

/** Estilo base comum: eixos recessivos, grid em hairline, tooltip na cor da superfície. */
export function baseOption(t: Tokens) {
  return {
    animationDuration: 300,
    textStyle: { fontFamily: 'system-ui, -apple-system, "Segoe UI", sans-serif', color: t.ink2 },
    tooltip: {
      backgroundColor: t.surface,
      borderColor: t.grid,
      textStyle: { color: t.ink, fontSize: 12 },
      extraCssText: 'box-shadow:0 4px 16px rgba(0,0,0,.15);font-variant-numeric:tabular-nums;',
    },
    aria: { enabled: true },
  }
}

export function EChart({
  build,
  height = 320,
  onClick,
  ariaLabel,
}: {
  build: (t: Tokens) => EChartsCoreOption
  height?: number
  onClick?: (params: { name: string; data: unknown; dataIndex: number; seriesName?: string }) => void
  ariaLabel: string
}) {
  const ref = useRef<HTMLDivElement>(null)
  const chartRef = useRef<echarts.ECharts | null>(null)
  const { theme } = useAppState()
  const clickRef = useRef(onClick)
  clickRef.current = onClick

  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current, undefined, { renderer: 'svg' })
    chartRef.current = chart
    chart.on('click', (p) => clickRef.current?.(p as never))
    const ro = new ResizeObserver(() => chart.resize())
    ro.observe(ref.current)
    return () => {
      ro.disconnect()
      chart.dispose()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    chartRef.current?.setOption(build(readTokens()), { notMerge: true })
  }, [build, theme])

  return <div ref={ref} role="img" aria-label={ariaLabel} style={{ height, width: '100%' }} />
}
