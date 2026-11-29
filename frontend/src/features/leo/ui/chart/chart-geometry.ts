export const CHART_WIDTH = 640;
export const CHART_HEIGHT = 260;
export const MARGIN = { top: 18, right: 18, bottom: 38, left: 54 };
export const PLOT_WIDTH = CHART_WIDTH - MARGIN.left - MARGIN.right;
export const PLOT_HEIGHT = CHART_HEIGHT - MARGIN.top - MARGIN.bottom;

export const yScale = (domain: [number, number]) => (value: number) =>
  MARGIN.top + PLOT_HEIGHT - ((value - domain[0]) / (domain[1] - domain[0] || 1)) * PLOT_HEIGHT;

export const band = (count: number) => (index: number) =>
  MARGIN.left + (PLOT_WIDTH / Math.max(count, 1)) * (index + 0.5);

export const barWidth = (count: number, share = 0.62) => (PLOT_WIDTH / Math.max(count, 1)) * share;
