import type { TimeseriesPoint } from "./types";

export interface ChartPoint extends TimeseriesPoint {
  alertValue: number | null;
}

export function shapeChartData(points: TimeseriesPoint[]): ChartPoint[] {
  return [...points]
    .sort((left, right) => left.date.localeCompare(right.date))
    .map((point) => ({ ...point, alertValue: point.is_alert ? point.value : null }));
}
