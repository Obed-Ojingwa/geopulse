import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import type { ApiKey, CreatedApiKey } from "../lib/types";

export default function ApiKeysPage() {
  const { token } = useAuth();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<CreatedApiKey | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadKeys = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      setKeys(await apiFetch<ApiKey[]>("/keys", token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load API keys.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadKeys();
  }, [loadKeys]);

  async function createKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const key = await apiFetch<CreatedApiKey>("/keys", token ?? undefined, {
        method: "POST",
        body: JSON.stringify({ name: name.trim() }),
      });
      setCreated(key);
      setName("");
      await loadKeys();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create API key.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(key: ApiKey) {
    if (key.revoked_at || !window.confirm(`Revoke the key “${key.name}”?`)) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch<void>(`/keys/${key.id}`, token ?? undefined, { method: "DELETE" });
      await loadKeys();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not revoke this key.");
    } finally {
      setBusy(false);
    }
  }

  async function copyKey() {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.key);
      setCopied(true);
    } catch {
      setError("Clipboard access was blocked. Select and copy the key manually.");
    }
  }

  return (
    <div className="page-content keys-page">
      <div className="page-heading">
        <div><p className="eyebrow">CUSTOMER DELIVERY</p><h1>API keys</h1><p className="page-subtitle">Create keys for read-only access to your GeoPulse data.</p></div>
      </div>
      <div className="keys-layout">
        <section className="key-create-card">
          <div className="section-heading"><div><p className="eyebrow">NEW CREDENTIAL</p><h2>Create an API key</h2></div><span className="key-shield" aria-hidden="true">⌑</span></div>
          <p>Keys can access your areas and measurements through the customer API. The full key is shown only once.</p>
          <form className="key-form" onSubmit={createKey}>
            <label htmlFor="key-name">Key name</label>
            <input id="key-name" maxLength={60} onChange={(event) => setName(event.target.value)} placeholder="e.g. Monthly reporting" required value={name} />
            <button className="button button-primary" disabled={busy || !name.trim()} type="submit">{busy ? "Creating…" : "Create key"}</button>
          </form>
          {created && (
            <div className="created-key" role="status">
              <div><strong>Your key is ready</strong><button className="text-button" onClick={() => setCreated(null)} type="button">Dismiss</button></div>
              <p>Copy it now. GeoPulse does not store the plaintext key.</p>
              <code>{created.key}</code>
              <button className="button button-secondary" onClick={() => void copyKey()} type="button">{copied ? "Copied" : "Copy key"}</button>
              <p className="curl-label">Example request</p>
              <pre><code>{`curl "${import.meta.env.VITE_API_URL || "http://localhost:8000"}/v1/aois" \\\n  -H "X-API-Key: ${created.key}"`}</code></pre>
            </div>
          )}
        </section>
        <section className="key-list-card">
          <div className="section-heading"><div><p className="eyebrow">YOUR CREDENTIALS</p><h2>Active and revoked keys</h2></div><span>{keys.length}</span></div>
          {error && <div className="notice notice-error" role="alert">{error}<button className="text-button" onClick={() => void loadKeys()} type="button">Retry</button></div>}
          {loading ? <div className="loading-state"><span className="spinner" />Loading keys…</div> : keys.length ? (
            <div className="key-list">{keys.map((key) => (
              <article className="key-row" key={key.id}>
                <span className={`key-icon ${key.revoked_at ? "key-icon-revoked" : ""}`} aria-hidden="true">⌑</span>
                <div className="key-details"><strong>{key.name}</strong><code>{key.prefix}••••••••</code><small>Created {formatDate(key.created_at)}{key.last_used_at ? ` · Last used ${formatDate(key.last_used_at)}` : ""}</small></div>
                <span className={`status-pill ${key.revoked_at ? "status-failed" : "status-done"}`}>{key.revoked_at ? "Revoked" : "Active"}</span>
                {!key.revoked_at && <button className="text-button danger-text" disabled={busy} onClick={() => void revokeKey(key)} type="button">Revoke</button>}
              </article>
            ))}</div>
          ) : !error && <div className="empty-state key-empty"><span className="empty-state-icon" aria-hidden="true">⌑</span><h3>No API keys yet</h3><p>Create a key to connect a reporting script or customer integration.</p></div>}
        </section>
      </div>
      <p className="api-docs-note">Need the full API reference? Open <a href={`${import.meta.env.VITE_API_URL || "http://localhost:8000"}/docs`} rel="noreferrer" target="_blank">interactive API docs</a>.</p>
    </div>
  );
}
