import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

const brlFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })
const brl0 = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 })
const intFmt = new Intl.NumberFormat('pt-BR')
const pctFmt = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1, minimumFractionDigits: 0 })

export const brl = (v: number | null | undefined) => (v == null ? '—' : brlFmt.format(v))
export const brlInt = (v: number | null | undefined) => (v == null ? '—' : brl0.format(v))
export const int = (v: number | null | undefined) => (v == null ? '—' : intFmt.format(v))
export const pct = (v: number | null | undefined) => (v == null ? '—' : `${pctFmt.format(v)}%`)

export function brlCompact(v: number): string {
  const a = Math.abs(v)
  if (a >= 1e6) return `R$ ${pctFmt.format(v / 1e6)} mi`
  if (a >= 1e3) return `R$ ${pctFmt.format(v / 1e3)} mil`
  return brl0.format(v)
}

export function dateBR(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}

export function dateTimeBR(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'America/Fortaleza',
  }).format(d).replace(',', '')
}

/** Número com vírgula decimal, para CSV aberto no Excel em português. */
export const decimalBR = (v: number) => v.toFixed(2).replace('.', ',')

export const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

export function normalize(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
}

export function toCSV(rows: Record<string, unknown>[], columns: { key: string; label: string }[]): string {
  const esc = (v: unknown) => {
    const s = v == null ? '' : String(v)
    return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const head = columns.map((c) => esc(c.label)).join(';')
  const body = rows.map((r) => columns.map((c) => esc(r[c.key])).join(';')).join('\r\n')
  return '﻿' + head + '\r\n' + body
}

export function download(filename: string, content: string, mime = 'text/csv;charset=utf-8') {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const ROTULO_LEITURA: Record<string, string> = {
  estruturado: 'Painel eletrônico estruturado',
  pdf_texto: 'Ata em PDF com texto',
  pdf_imagem_sem_texto: 'Ata escaneada sem texto',
  ata_nao_publicada: 'Ata não publicada',
}

export const ROTULO_VOTO: Record<string, string> = {
  sim: 'Sim',
  nao: 'Não',
  abstencao: 'Abstenção',
  ausente: 'Ausente',
  nao_votou: 'Não votou',
  nao_votou_presidencia: 'Presidência (não vota)',
}

export const ROTULO_PRESENCA: Record<string, string> = {
  presente: 'Presente',
  ausencia_justificada: 'Ausência justificada',
  ausencia_nao_justificada: 'Ausência não justificada',
  nao_consta: 'Sem registro legível',
}

export const ROTULO_RECORTE: Record<string, string> = {
  '90d': 'Últimos 90 dias',
  ano_atual: 'Ano atual',
  mandato: 'Todo o mandato',
}

export const MESES_LONGOS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
