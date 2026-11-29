// biome-ignore-all lint/a11y/noStaticElementInteractions: an SVG hover is a pointer aid; the table shows the same values in text.
"use client";

import { useLocale, useTranslations } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { formatDay } from "../../domain/chart-values";
import { chartColor } from "./chart-colors";
import { clipped, dateOf, daysBetween, field } from "./chart-data";
import { CHART_HEIGHT, CHART_WIDTH, MARGIN } from "./chart-geometry";
import { ChartEmpty, ChartSvg, useChartTooltip } from "./chart-svg";

type Task = { label: string; start: Date; end: Date };

const LABEL_WIDTH = 112;
const TOP = 18;
const BOTTOM = 34;
const MAX_TASKS = 18;

function tasksOf(spec: ChartSpec): Task[] {
  const labelKey = field(spec, "label");
  const startKey = field(spec, "start");
  const endKey = field(spec, "end");
  const tasks: Task[] = [];
  for (const row of spec.rows) {
    const start = dateOf(row[startKey]);
    const end = dateOf(row[endKey]);
    if (!start || !end) continue;
    tasks.push({
      label: String(row[labelKey] ?? ""),
      start: start <= end ? start : end,
      end: start <= end ? end : start,
    });
  }
  return tasks;
}

function GanttBars({ tasks, from, span, rowHeight }: { tasks: Task[]; from: number; span: number; rowHeight: number }) {
  const locale = useLocale();
  const t = useTranslations("leo");
  const show = useChartTooltip();
  const width = CHART_WIDTH - LABEL_WIDTH - MARGIN.right;
  const x = (date: Date) => LABEL_WIDTH + ((date.getTime() - from) / span) * width;
  return (
    <>
      {tasks.map((task, index) => {
        const top = TOP + rowHeight * index + rowHeight * 0.2;
        const barHeight = Math.max(rowHeight * 0.6, 6);
        const start = x(task.start);
        const end = Math.max(x(task.end), start + 2);
        const tooltip = (event: { clientX: number; clientY: number }) =>
          show(event, task.label, [
            `${t("chart.stat.start")} ${formatDay(locale, task.start)}`,
            `${t("chart.stat.end")} ${formatDay(locale, task.end)}`,
            `${t("chart.stat.days")} ${Math.round(daysBetween(task.start, task.end))}`,
          ]);
        return (
          <g key={`${task.label}-${index}`} onMouseEnter={tooltip} onMouseMove={tooltip}>
            <text
              x={LABEL_WIDTH - 8}
              y={top + barHeight / 2 + 3}
              textAnchor="end"
              fill="var(--foreground)"
              fontSize={9}
            >
              {clipped(task.label, LABEL_WIDTH - 14, 5)}
            </text>
            <rect x={start} y={top} width={end - start} height={barHeight} rx={3} fill={chartColor(index)} />
          </g>
        );
      })}
    </>
  );
}

export function GanttPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const tasks = tasksOf(spec);
  if (tasks.length === 0) return <ChartEmpty />;
  const shown = tasks.slice(0, MAX_TASKS);
  const from = Math.min(...shown.map((task) => task.start.getTime()));
  const to = Math.max(...shown.map((task) => task.end.getTime()));
  const span = to - from || 86_400_000;
  const width = CHART_WIDTH - LABEL_WIDTH - MARGIN.right;
  const rowHeight = (CHART_HEIGHT - TOP - BOTTOM) / shown.length;
  const tickCount = 4;
  const x = (date: Date) => LABEL_WIDTH + ((date.getTime() - from) / span) * width;
  return (
    <ChartSvg viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} label={label}>
      {Array.from({ length: tickCount }, (_, index) => {
        const at = new Date(from + (span * index) / (tickCount - 1));
        return (
          <g key={`tick-${index}`}>
            <line
              x1={x(at)}
              x2={x(at)}
              y1={TOP - 6}
              y2={CHART_HEIGHT - BOTTOM + 6}
              stroke="var(--border)"
              strokeWidth={1}
            />
            <text
              x={x(at)}
              y={CHART_HEIGHT - BOTTOM + 22}
              textAnchor={index === 0 ? "start" : index === tickCount - 1 ? "end" : "middle"}
              fill="var(--muted-foreground)"
              fontSize={9}
            >
              {formatDay(locale, at)}
            </text>
          </g>
        );
      })}
      <GanttBars tasks={shown} from={from} span={span} rowHeight={rowHeight} />
    </ChartSvg>
  );
}
