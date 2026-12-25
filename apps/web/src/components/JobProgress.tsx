import { useEffect, useState } from "react";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { apiFetch, apiUrl } from "../lib/api";
import type { Job } from "../lib/types";

interface JobProgressProps {
  job: Job | null;
  token: string;
  onChange?: (job: Job) => void;
}

const finished = (job: Job) => job.status === "done" || job.status === "failed";

export default function JobProgress({ job: initialJob, token, onChange }: JobProgressProps) {
  const [job, setJob] = useState(initialJob);
  const [streamError, setStreamError] = useState<string | null>(null);

  useEffect(() => {
    setJob(initialJob);
  }, [initialJob]);

  useEffect(() => {
    if (!job || finished(job)) return;
    const controller = new AbortController();
    let active = true;
    let currentJob = job;

    const update = (next: Job) => {
      currentJob = next;
      setJob(next);
      onChange?.(next);
    };

    const poll = async () => {
      setStreamError("Live updates are unavailable. Checking progress every 2 seconds.");
      while (active && !finished(currentJob)) {
        try {
          await new Promise((resolve) => window.setTimeout(resolve, 2000));
          if (!active) return;
          update(await apiFetch<Job>(`/jobs/${currentJob.id}`, token));
        } catch (cause) {
          if (!active) return;
          setStreamError(cause instanceof Error ? cause.message : "Could not refresh job progress.");
          await new Promise((resolve) => window.setTimeout(resolve, 4000));
        }
      }
    };

    void fetchEventSource(apiUrl(`/jobs/${job.id}/events`), {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
      openWhenHidden: true,
      async onopen(response) {
        if (!response.ok) throw new Error(`Progress stream returned ${response.status}.`);
      },
      onmessage(event) {
        if (event.event !== "progress" || !event.data) return;
        try {
          update(JSON.parse(event.data) as Job);
          setStreamError(null);
          if (finished(currentJob)) controller.abort();
        } catch (cause) {
          if (cause instanceof SyntaxError) throw new Error("The progress stream returned invalid data.");
          throw cause;
        }
      },
      onclose() {
        if (!finished(currentJob)) throw new Error("The progress stream closed before the job finished.");
      },
      onerror(cause) {
        throw cause;
      },
    }).catch((cause: unknown) => {
      if (active && !controller.signal.aborted) {
        setStreamError(cause instanceof Error ? cause.message : "Live progress failed.");
        void poll();
      }
    });

    return () => {
      active = false;
      controller.abort();
    };
  }, [job?.id, token]);

  if (!job) return null;
  const progress = Math.max(0, Math.min(100, job.progress));
  return (
    <section className={`job-progress ${job.status === "failed" ? "job-failed" : ""}`} aria-live="polite">
      <div className="job-progress-top">
        <div>
          <p className="eyebrow">SATELLITE PROCESSING</p>
          <strong>{job.status === "done" ? "Processing complete" : job.status === "failed" ? "Processing failed" : job.message || "Preparing scenes"}</strong>
        </div>
        <span className={`status-pill status-${job.status}`}>{job.status}</span>
      </div>
      <div
        className="progress-track"
        role="progressbar"
        aria-label="Ingestion progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
      >
        <span style={{ width: `${progress}%` }} />
      </div>
      <div className="job-progress-bottom">
        <span>{progress}%</span>
        <span>{job.error || streamError || job.message}</span>
      </div>
    </section>
  );
}
