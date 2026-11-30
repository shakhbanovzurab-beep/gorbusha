import type { CalendarOptions, DayCellInfo } from '@fullcalendar/react'
import { cn } from "cn"


export const xxsTextClass = 'text-[0.6875rem]/[1.090909]'

export const blockPointerResizerClass = 'absolute hidden group-hover:block'
export const rowPointerResizerClass = `${blockPointerResizerClass} inset-y-0 w-2`
export const columnPointerResizerClass = `${blockPointerResizerClass} inset-x-0 h-2`

export const blockTouchResizerClass = 'absolute size-2 border border-(--fc-event-color) bg-background rounded-full'
export const rowTouchResizerClass = `${blockTouchResizerClass} top-1/2 -mt-1`
export const columnTouchResizerClass = `${blockTouchResizerClass} left-1/2 -ml-1`

const GRID_LINE = 'color-mix(in oklab, var(--foreground) 9%, transparent)'
const BLEED = 10
const LINE = 'data-calendar-grid-line'

function add(el: HTMLElement, kind: string, style: Partial<CSSStyleDeclaration>) {
  if (el.querySelector(`[${LINE}="${kind}"]`)) return
  if (getComputedStyle(el).position === 'static') el.style.position = 'relative'
  const span = document.createElement('span')
  span.setAttribute(LINE, kind)
  span.setAttribute('aria-hidden', 'true')
  Object.assign(span.style, {
    position: 'absolute',
    pointerEvents: 'none',
    background: GRID_LINE,
    zIndex: '1',
    ...style,
  })
  el.appendChild(span)
}

function hasNextDayRow(el: HTMLElement): boolean {
  let row = el.closest('[role="row"]')?.nextElementSibling
  while (row) {
    if (row.querySelector('[data-date]')) return true
    row = row.nextElementSibling
  }
  return false
}

/** A hairline at the start of a column, running a little past the cell above and below. */
export const bleedGridColumn = (el: HTMLElement, first = false) => {
  const rtl = getComputedStyle(el).direction === 'rtl'
  el.style.setProperty('border-inline-start', '0', 'important')
  el.style.setProperty('border-inline-end', '0', 'important')
  el.style.setProperty('overflow', 'visible', 'important')
  if (!first) {
    add(el, 'column', {
      [rtl ? 'right' : 'left']: '0',
      top: `-${BLEED}px`,
      bottom: `-${BLEED}px`,
      width: '1px',
    })
  }
}

/** Row and column hairlines that run past the calendar on every side; no outer frame. */
export const bleedGridCell = (el: HTMLElement) => {
  const first = !el.previousElementSibling
  bleedGridColumn(el, first)
  el.style.setProperty('border', '0', 'important')
  const header = el.getAttribute('role') === 'columnheader'
  if (header || hasNextDayRow(el)) {
    add(el, 'row', {
      left: `-${BLEED}px`,
      right: `-${BLEED}px`,
      bottom: '0',
      height: '1px',
    })
  }
}


export const tallDayCellBottomClass = 'min-h-3'
export const getShortDayCellBottomClass = (info: DayCellInfo) => cn(
  !info.isNarrow && 'min-h-0.5'
)

export const dayRowCommonClasses: CalendarOptions = {

  /* Day Row > List-Item Event
  ----------------------------------------------------------------------------------------------- */

  listItemEventClass: (info) => cn(
    'mb-px p-px rounded-sm',
    info.isNarrow ? 'mx-0.5' : 'mx-1',
    info.isSelected
      ? 'bg-foreground/5'
      : 'hover:bg-foreground/5',
  ),
  listItemEventInnerClass: (info) => cn(
    'flex flex-row items-center justify-between',
    info.isNarrow
      ? `py-px ${xxsTextClass}`
      : 'py-0.5 text-xs',
  ),
  listItemEventTimeClass: (info) => cn(
    info.isNarrow ? 'px-px' : 'px-0.5',
    'order-1 whitespace-nowrap overflow-hidden shrink-1',
  ),
  listItemEventTitleClass: (info) => cn(
    info.isNarrow ? 'px-px' : 'px-0.5',
    'font-medium whitespace-nowrap overflow-hidden shrink-100',
    info.timeText && 'text-ellipsis',
  ),

  /* Day Row > Row Event
  ----------------------------------------------------------------------------------------------- */

  rowEventClass: (info) => cn(
    info.isStart && (info.isNarrow ? 'ms-0.5' : 'ms-1'),
    info.isEnd && (info.isNarrow ? 'me-0.5' : 'me-1'),
  ),
  rowEventInnerClass: (info) => cn(info.isNarrow ? 'py-px' : 'py-0.5'),

  /* Day Row > More-Link
  ----------------------------------------------------------------------------------------------- */

  rowMoreLinkClass: (info) => cn(
    'mb-px border rounded-sm',
    info.isNarrow
      ? 'mx-0.5 border-primary hover:bg-foreground/5'
      : 'self-start mx-1 border-transparent bg-foreground/5 hover:bg-foreground/10',
  ),
  rowMoreLinkInnerClass: (info) => cn(
    info.isNarrow
      ? `p-px ${xxsTextClass}`
      : 'p-0.5 text-xs',
  ),
}
