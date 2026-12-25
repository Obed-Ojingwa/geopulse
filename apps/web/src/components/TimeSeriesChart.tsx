import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { shapeChartData } from "../lib/chartData";
import type { IndexName, TimeseriesPoint } from "../lib/types";

const INDEX_LABELS: Record<IndexName, string> = {
  ndvi: "Vegetation (NDVI)",
  ndwi: "Water (NDWI)",
  ndbi: "Built-up (NDBI)",
};

const INDEX_COLORS: Record<IndexName, string> = {
  ndvi: "#168263",
  ndwi: "#326dc1",
  ndbi: "#bb671b",
};

interface TimeSeriesChartProps {
  points: TimeseriesPoint[];
  index: IndexName;
  onIndexChange?: (index: IndexName) => void;
  compact?: boolean;
}

export default function TimeSeriesChart({ points, index, onIndexChange, compact = false }: TimeSeriesChartProps) {
  const data = shapeChartData(points);
  return (
    <section className={`chart-card ${compact ? "chart-card-compact" : ""}`} aria-label={`${INDEX_LABELS[index]} chart`}>
      {!compact && (
        <div className="chart-heading">
          <div>
            <p className="eyebrow">OBSERVATION HISTORY</p>
            <h2>Index over time</h2>
          </div>
          {onIndexChange && (
            <div className="segmented-control" role="group" aria-label="Choose satellite index">
              {(["ndvi", "ndwi", "ndbi"] as const).map((option) => (
                <button
                  className={index === option ? "selected" : ""}
                  key={option}
                  onClick={() => onIndexChange(option)}
                  type="button"
                >
                  {option.toUpperCase()}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
      {data.length ? (
        <div className={compact ? "sparkline-chart" : "timeseries-chart"}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={compact ? { top: 4, right: 4, bottom: 4, left: 4 } : { top: 12, right: 14, bottom: 4, left: 4 }}>
              {!compact && <CartesianGrid stroke="#e9efeb" vertical={false} />}
              {!compact && (
                <XAxis
                  dataKey="date"
                  tickFormatter={(value: string) => new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "2-digit" })}
                  tickLine={false}
                  axisLine={false}
                  minTickGap={32}
                />
              )}
              {!compact && (
                <YAxis
                  domain={[-1, 1]}
                  tickFormatter={(value: number) => value.toFixed(1)}
                  tickLine={false}
                  axisLine={false}
                  width={42}
                />
              )}
              {!compact && (
                <Tooltip
                  labelFormatter={(value) => new Date(`${value}T00:00:00`).toLocaleDateString()}
                  formatter={(value) => [Number(value).toFixed(3), INDEX_LABELS[index]]}
                />
              )}
              <Line
                type="monotone"
                dataKey="value"
                stroke={INDEX_COLORS[index]}
                strokeWidth={compact ? 2 : 2.5}
                dot={compact ? false : { r: 2.5, fill: INDEX_COLORS[index], strokeWidth: 0 }}
                activeDot={compact ? false : { r: 5 }}
                connectNulls={false}
                isAnimationActive={false}
              />
              {!compact &&
                data
                  .filter((point) => point.is_alert)
                  .map((point) => (
                    <ReferenceDot
                      key={point.observation_id}
                      x={point.date}
                      y={point.value}
                      r={5}
                      fill="#d97724"
                      stroke="#fff"
                      strokeWidth={2}
                    />
                  ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="chart-empty">
          <span className="empty-chart-mark" aria-hidden="true">⌁</span>
          <p>No clear satellite observations yet.</p>
          <span>New measurements appear after a processing job completes.</span>
        </div>
      )}
      {!compact && <p className="chart-footnote">Index values range from −1 to 1. Alert points are marked in amber.</p>}
    </section>
  );
}
