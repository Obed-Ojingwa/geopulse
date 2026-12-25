import { useEffect, useState } from "react";
import { ApiConnectionError, apiFetch } from "../lib/api";

export default function ApiStatus() {
  const [problem, setProblem] = useState<"waking" | "connection" | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    let delay = 2000;
    let timer = 0;

    const check = async () => {
      const controller = new AbortController();
      const slowTimer = window.setTimeout(() => {
        if (active) setProblem("waking");
      }, 2500);
      const abortTimer = window.setTimeout(() => controller.abort(), 10000);
      try {
        const health = await apiFetch<{ status: string; db: "ok" | "down" }>("/health", undefined, { signal: controller.signal });
        if (health.status !== "ok" || health.db !== "ok") throw new Error("The service is not ready yet.");
        if (active) setProblem(null);
        delay = 2000;
      } catch (cause) {
        if (active) setProblem(cause instanceof ApiConnectionError ? "connection" : "waking");
        delay = Math.min(delay * 2, 20000);
      } finally {
        window.clearTimeout(slowTimer);
        window.clearTimeout(abortTimer);
      }
      if (active) timer = window.setTimeout(check, delay);
    };
    void check();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [retry]);

  if (!problem) return null;
  const connectionProblem = problem === "connection";
  return (
    <div className="server-waking" role="status">
      <span className="status-pulse" aria-hidden="true" />
      <div>
        <strong>{connectionProblem ? "The app cannot reach the API" : "The server is waking up"}</strong>
        <span>
          {connectionProblem
            ? "Check the API URL and make sure Render allows this site's exact origin in its CORS settings."
            : "Free hosting can take up to a minute to respond. Your work is safe."}
        </span>
      </div>
      <button className="text-button" onClick={() => setRetry((value) => value + 1)} type="button">
        Retry now
      </button>
    </div>
  );
}
