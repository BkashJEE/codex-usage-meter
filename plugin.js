/** Codex Usage Meter v0.2.1 — live Codex subscription limits in Hermes Desktop. */
import {
  Codicon,
  Popover,
  PopoverContent,
  PopoverTrigger,
  STATUSBAR_AREAS,
  useQuery
} from '@hermes/plugin-sdk'
import { jsx, jsxs } from 'react/jsx-runtime'
import { useRef, useState } from 'react'

const ID = 'codex-usage-meter'
let rest

function clampPercent(value) {
  const number = Number(value)
  return Number.isFinite(number) ? Math.max(0, Math.min(100, number)) : 0
}

function formatReset(epochSeconds) {
  const value = Number(epochSeconds)
  if (!Number.isFinite(value) || value <= 0) return 'Reset time unavailable'
  return new Intl.DateTimeFormat(undefined, {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'
  }).format(new Date(value * 1000))
}

function formatTokens(value) {
  const number = Number(value)
  if (!Number.isFinite(number) || number < 0) return 'Unavailable'
  return new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(number)
}

function Gauge({ remaining }) {
  const value = clampPercent(remaining)
  return jsx('div', {
    className: 'h-1.5 overflow-hidden rounded-full bg-(--ui-fill-secondary)',
    children: jsx('div', {
      className: 'h-full rounded-full bg-(--ui-accent) transition-[width]',
      style: { width: `${value}%` }
    })
  })
}

function UsageRow({ window }) {
  return jsxs('div', {
    className: 'space-y-1.5',
    children: [
      jsxs('div', {
        className: 'flex items-center justify-between gap-4 text-xs',
        children: [
          jsx('span', { className: 'text-(--ui-text-secondary)', children: window.label }),
          jsx('strong', { className: 'font-medium text-(--ui-text-primary)', children: `${Math.round(window.remainingPercent)}% left` })
        ]
      }),
      jsx(Gauge, { remaining: window.remainingPercent }),
      jsx('div', { className: 'text-[0.6875rem] text-(--ui-text-quaternary)', children: `Resets ${formatReset(window.resetsAt)}` })
    ]
  })
}

function PlatformRow({ source }) {
  const share = clampPercent(source.sharePercent)
  return jsxs('div', {
    className: 'space-y-1',
    children: [
      jsxs('div', {
        className: 'flex items-center justify-between gap-3 text-[0.6875rem]',
        children: [
          jsx('span', { className: 'truncate text-(--ui-text-secondary)', children: source.label }),
          jsx('span', { className: 'shrink-0 text-(--ui-text-primary)', children: `${formatTokens(source.tokens)} · ${Math.round(share)}%` })
        ]
      }),
      jsx('div', {
        className: 'h-1 overflow-hidden rounded-full bg-(--ui-fill-secondary)',
        children: jsx('div', {
          className: 'h-full rounded-full bg-(--ui-accent-secondary)',
          style: { width: `${share}%` }
        })
      })
    ]
  })
}

function UsageMeter() {
  const [open, setOpen] = useState(false)
  const closeTimer = useRef(null)
  const keepOpen = () => {
    if (closeTimer.current) clearTimeout(closeTimer.current)
    closeTimer.current = null
    setOpen(true)
  }
  const closeSoon = () => {
    if (closeTimer.current) clearTimeout(closeTimer.current)
    closeTimer.current = setTimeout(() => setOpen(false), 70)
  }
  const query = useQuery({
    queryKey: [ID, 'usage'],
    queryFn: () => rest('/usage', { timeoutMs: 20000 }),
    refetchInterval: 60_000,
    staleTime: 45_000,
    retry: 1
  })
  const data = query.data
  const windows = Array.isArray(data?.windows) ? data.windows : []
  const attribution = data?.attribution && typeof data.attribution === 'object' ? data.attribution : null
  const sources = Array.isArray(attribution?.sources) ? attribution.sources : []
  const topSource = sources[0] || null
  const remaining = windows.length ? Math.min(...windows.map(item => clampPercent(item.remainingPercent))) : null
  const stale = data?.fetchedAt ? Date.now() - data.fetchedAt > 180_000 : false
  const label = query.isError
    ? 'Codex —'
    : remaining == null
      ? 'Codex …'
      : `Codex ${Math.round(remaining)}%`
  const tone = query.isError || stale || (remaining != null && remaining <= 20)
    ? 'text-(--ui-warning)'
    : 'text-(--ui-text-tertiary)'

  return jsx(Popover, {
    open,
    onOpenChange: setOpen,
    children: jsxs('div', {
      onMouseEnter: keepOpen,
      onMouseLeave: closeSoon,
      children: [
        jsx(PopoverTrigger, {
          asChild: true,
          children: jsxs('button', {
            type: 'button',
            className: `inline-flex h-full items-center gap-1 px-1.5 text-[0.6875rem] ${tone} hover:text-(--ui-text-primary)`,
            title: query.isError ? 'Codex usage unavailable' : 'Hover or click for Codex limits and platform usage',
            children: [jsx(Codicon, { name: 'dashboard', className: 'text-[0.75rem]' }), label]
          })
        }),
        jsx(PopoverContent, {
          align: 'end',
          sideOffset: 6,
          onMouseEnter: keepOpen,
          onMouseLeave: closeSoon,
          className: 'relative w-80 overflow-hidden space-y-3 p-3',
          children: query.isError
            ? jsxs('div', {
                className: 'space-y-1 text-xs',
                children: [
                  jsx('div', { className: 'font-medium text-(--ui-warning)', children: 'Codex usage unavailable' }),
                  jsx('div', { className: 'text-(--ui-text-tertiary)', children: query.error?.message || 'Refresh will retry automatically.' })
                ]
              })
            : jsxs('div', {
                className: 'space-y-3',
                children: [
                  jsxs('div', {
                    className: 'flex items-center justify-between',
                    children: [
                      jsx('div', { className: 'text-xs font-medium', children: 'Codex limits' }),
                      jsx('div', { className: 'text-[0.625rem] uppercase tracking-wide text-(--ui-text-quaternary)', children: data?.planType || '' })
                    ]
                  }),
                  ...windows.map(item => jsx(UsageRow, { window: item }, item.key)),
                  attribution ? jsxs('div', {
                    className: 'space-y-2.5 border-t border-(--ui-stroke-secondary) pt-3',
                    children: [
                      jsxs('div', {
                        className: 'flex items-center justify-between gap-3',
                        children: [
                          jsx('div', { className: 'text-xs font-medium', children: 'Who is using Codex tokens?' }),
                          jsx('div', { className: 'text-[0.625rem] uppercase tracking-wide text-(--ui-warning)', children: 'Local estimate' })
                        ]
                      }),
                      attribution.accountToday ? jsxs('div', {
                        className: 'flex items-center justify-between rounded-md bg-(--ui-fill-secondary) px-2 py-1.5 text-[0.6875rem]',
                        children: [
                          jsx('span', { className: 'text-(--ui-text-secondary)', children: `Account total · ${attribution.accountToday.date}` }),
                          jsx('strong', { className: 'font-medium', children: formatTokens(attribution.accountToday.tokens) })
                        ]
                      }) : null,
                      topSource ? jsxs('div', {
                        className: 'text-[0.6875rem] text-(--ui-text-tertiary)',
                        children: ['Highest local source: ', jsx('strong', { className: 'font-medium text-(--ui-text-primary)', children: `${topSource.label} (${Math.round(topSource.sharePercent)}%)` })]
                      }) : null,
                      ...sources.map(source => jsx(PlatformRow, { source }, source.label))
                    ]
                  }) : null,
                  stale ? jsx('div', { className: 'text-[0.6875rem] text-(--ui-warning)', children: 'Data is stale; retrying automatically.' }) : null,
                  jsx('style', {
                    children: '.codex-meter-chase-static{display:none}@media (prefers-reduced-motion:reduce){.codex-meter-chase-runner{display:none}.codex-meter-chase-static{display:block}}'
                  }),
                  jsx('svg', {
                    className: 'pointer-events-none absolute inset-0 z-10 h-full w-full',
                    'aria-hidden': true,
                    preserveAspectRatio: 'none',
                    viewBox: '0 0 320 320',
                    children: jsxs('g', {
                      fill: 'none',
                      stroke: '#e1deff',
                      strokeLinecap: 'butt',
                      vectorEffect: 'non-scaling-stroke',
                      children: [
                        jsx('rect', {
                          x: 2,
                          y: 2,
                          width: 316,
                          height: 316,
                          rx: 8,
                          strokeWidth: 0.8,
                          opacity: 0.12
                        }),
                        jsx('rect', {
                          className: 'codex-meter-chase-runner',
                          x: 2,
                          y: 2,
                          width: 316,
                          height: 316,
                          rx: 8,
                          strokeDasharray: '290 960',
                          strokeWidth: 4,
                          opacity: 0.23,
                          style: { filter: 'blur(3px)' },
                          children: jsx('animate', {
                            attributeName: 'stroke-dashoffset',
                            from: 0,
                            to: -1250,
                            dur: '2.2s',
                            repeatCount: 'indefinite'
                          })
                        }),
                        jsx('rect', {
                          className: 'codex-meter-chase-runner',
                          x: 2,
                          y: 2,
                          width: 316,
                          height: 316,
                          rx: 8,
                          strokeDasharray: '220 1030',
                          strokeWidth: 1.1,
                          opacity: 0.33,
                          children: jsx('animate', {
                            attributeName: 'stroke-dashoffset',
                            from: 0,
                            to: -1250,
                            dur: '2.2s',
                            repeatCount: 'indefinite'
                          })
                        }),
                        jsx('rect', {
                          className: 'codex-meter-chase-runner',
                          x: 2,
                          y: 2,
                          width: 316,
                          height: 316,
                          rx: 8,
                          strokeDasharray: '78 1172',
                          strokeWidth: 1.35,
                          opacity: 0.92,
                          children: jsx('animate', {
                            attributeName: 'stroke-dashoffset',
                            from: 0,
                            to: -1250,
                            dur: '2.2s',
                            repeatCount: 'indefinite'
                          })
                        }),
                        jsx('rect', {
                          className: 'codex-meter-chase-static',
                          x: 2,
                          y: 2,
                          width: 316,
                          height: 316,
                          rx: 8,
                          strokeDasharray: '78 1172',
                          strokeWidth: 1.35,
                          opacity: 0.46
                        })
                      ]
                    })
                  })
                ]
              })
        })
      ]
    })
  })
}

export default {
  id: ID,
  name: 'Codex Usage Meter',
  register(ctx) {
    rest = ctx.rest
    ctx.register({
      id: 'status',
      area: STATUSBAR_AREAS.right,
      order: 112,
      render: () => jsx(UsageMeter, {})
    })
  }
}
