import { useState, type FormEvent } from "react";
import { apiFetch } from "../lib/api";
import type { AiQuery, Brief, IndexName } from "../lib/types";
import TimeSeriesChart from "./TimeSeriesChart";

interface AiPanelProps {
  token: string;
  aoiId: string;
}

const EXAMPLE_QUESTION = "Ask about this area, its trends, or distance to [longitude, latitude]";

export default function AiPanel({ token, aoiId }: AiPanelProps) {
  const [question, setQuestion] = useState("");
  const [query, setQuery] = useState<AiQuery | null>(null);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [busy, setBusy] = useState<"query" | "brief" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function runQuery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy("query");
    setError(null);
    setQuery(null);
    try {
      setQuery(
        await apiFetch<AiQuery>("/ai/query", token, {
          method: "POST",
          body: JSON.stringify({ question, current_aoi_id: aoiId }),
        }),
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The analyst query could not be completed.");
    } finally {
      setBusy(null);
    }
  }

  async function createBrief() {
    setBusy("brief");
    setError(null);
    setBrief(null);
    try {
      setBrief(await apiFetch<Brief>(`/ai/brief/${aoiId}`, token, { method: "POST" }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The analyst brief could not be generated.");
    } finally {
      setBusy(null);
    }
  }

  const queryIndex: IndexName = query?.timeseries?.index ?? "ndvi";
  return (
    <section className="ai-panel">
      <div className="ai-panel-heading">
        <div>
          <p className="eyebrow">AI ANALYST</p>
          <h2>Ask about this area</h2>
        </div>
        <span className="ai-spark" aria-hidden="true">✳</span>
      </div>
      <form className="ai-query-form" onSubmit={runQuery}>
        <label className="sr-only" htmlFor="ai-question">Ask a question about satellite observations</label>
        <input
          id="ai-question"
          maxLength={300}
          minLength={3}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={EXAMPLE_QUESTION}
          value={question}
        />
        <button className="button button-primary" disabled={busy !== null || question.trim().length < 3} type="submit">
          {busy === "query" ? "Thinking…" : "Ask"}
        </button>
      </form>
      <p className="quiet-note">
        Ask about this area, its satellite trends, Nigeria state, or distance to a saved area or coordinates
        in [longitude, latitude] order. Answers stay within GeoPulse's geospatial scope.
      </p>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {query && (
        <div className={`ai-answer ${query.intent !== "timeseries" ? "ai-answer-text-only" : ""}`} aria-live="polite">
          <p className="ai-answer-text">{query.message}</p>
          {query.timeseries && (
            <TimeSeriesChart points={query.timeseries.points} index={queryIndex} compact />
          )}
          {query.source === "rules" && <span className="source-note">Query interpreted with the built-in rules.</span>}
          {query.intent === "timeseries" && !query.timeseries && <span className="source-note">No chart was generated.</span>}
        </div>
      )}
      <div className="brief-heading">
        <div>
          <h3>Analyst brief</h3>
          <p>Every sentence links back to the observations it describes.</p>
        </div>
        <button className="button button-secondary" disabled={busy !== null} onClick={createBrief} type="button">
          {busy === "brief" ? "Writing…" : "Generate brief"}
        </button>
      </div>
      {brief && (
        <div className="brief-content" aria-live="polite">
          {brief.note && <p className="quiet-note">{brief.note}</p>}
          {brief.sentences.map((sentence, index) => (
            <article className="brief-sentence" key={`${index}-${sentence.text}`}>
              <p>{sentence.text}</p>
              <small>
                Source observations: {sentence.observation_ids.length
                  ? sentence.observation_ids.map((id, sourceIndex) => (
                      <span key={id}>
                        {sourceIndex > 0 && ", "}
                        <a href={`#observation-${id}`}>{id.slice(0, 8)}</a>
                      </span>
                    ))
                  : "none supplied"}
              </small>
            </article>
          ))}
          <span className="source-note">
            {brief.source === "gemini" ? "Generated with Gemini and checked against source values." : "Deterministic fallback brief."}
          </span>
        </div>
      )}
    </section>
  );
}
