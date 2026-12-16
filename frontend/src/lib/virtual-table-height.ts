/** The measured row height, or the estimate when the row has no layout box (hidden). */
export function measuredRowHeight(measured: number, fallback: number): number {
  return measured > 0 ? measured : fallback;
}
