import { describe, expect, it } from "vitest";
import { shapeChartData } from "./chartData";
import type { TimeseriesPoint } from "./types";

const point = (date: string, isAlert: boolean): TimeseriesPoint => ({
  observation_id: date,
  date,
  value: 0.42,
  valid_fraction: 0.91,
  baseline_median: 0.4,
  expected_low: 0.2,
  expected_high: 0.6,
  z_score: isAlert ? 2.8 : 0.5,
  baseline: "history",
  is_alert: isAlert,
});

describe("shapeChartData", () => {
  it("sorts observations chronologically and marks alert values without altering measurements", () => {
    const shaped = shapeChartData([point("2026-06-01", true), point("2026-01-01", false)]);

    expect(shaped.map(({ date }) => date)).toEqual(["2026-01-01", "2026-06-01"]);
    expect(shaped[0].alertValue).toBeNull();
    expect(shaped[1].alertValue).toBe(0.42);
    expect(shaped[1].value).toBe(0.42);
  });
});
