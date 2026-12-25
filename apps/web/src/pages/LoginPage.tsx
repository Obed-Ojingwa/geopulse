import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";

export default function LoginPage() {
  const { token, localMode, signIn, signUp, error: sessionError } = useAuth();
  const [creatingAccount, setCreatingAccount] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const destination = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || "/";

  if (token) return <Navigate to="/" replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = creatingAccount ? await signUp(email, password) : await signIn(email, password);
      if (result.confirmation) {
        setMessage("Check your email to confirm your account, then sign in.");
      } else {
        navigate(destination, { replace: true });
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign-in failed. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-visual">
        <div className="login-visual-top">
          <img alt="" src="/pulse.svg" />
          <span>GEOPULSE</span>
        </div>
        <div className="login-visual-copy">
          <p className="eyebrow">SATELLITE INSIGHTS, MADE CLEAR</p>
          <h1>See how your landscape changes.</h1>
          <p>Bring satellite observations, thoughtful analysis and practical decisions into one place.</p>
        </div>
        <div className="login-visual-footer">
          <span className="orbit-line" aria-hidden="true" />
          <span>Sentinel-2 · Earth Search · PostGIS</span>
        </div>
      </section>
      <section className="login-form-side">
        <div className="login-form-wrap">
          <Link className="mobile-brand" to="/">
            <img alt="" src="/pulse.svg" /> GeoPulse
          </Link>
          <p className="eyebrow">{localMode ? "LOCAL WORKSPACE" : "YOUR WORKSPACE"}</p>
          <h2>{creatingAccount ? "Create your account" : "Welcome back"}</h2>
          <p className="login-subtitle">
            {localMode ? "Use any email to open the local demo." : "Sign in to view your areas and satellite data."}
          </p>
          <form className="login-form" onSubmit={submit}>
            <label htmlFor="email">Email address</label>
            <input
              autoComplete="email"
              id="email"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
            {!localMode && (
              <>
                <label htmlFor="password">Password</label>
                <input
                  autoComplete={creatingAccount ? "new-password" : "current-password"}
                  id="password"
                  minLength={8}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </>
            )}
            {(error || sessionError) && <p className="inline-error" role="alert">{error || sessionError}</p>}
            {message && <p className="inline-success" role="status">{message}</p>}
            <button className="button button-primary button-wide" disabled={busy} type="submit">
              {busy ? "Please wait…" : localMode ? "Continue to local demo" : creatingAccount ? "Create account" : "Sign in"}
            </button>
          </form>
          {!localMode && (
            <p className="auth-toggle">
              {creatingAccount ? "Already have an account?" : "New to GeoPulse?"}{" "}
              <button onClick={() => { setCreatingAccount(!creatingAccount); setError(null); setMessage(null); }} type="button">
                {creatingAccount ? "Sign in" : "Create an account"}
              </button>
            </p>
          )}
          <p className="login-legal">Your account protects your areas, analysis and API keys.</p>
        </div>
      </section>
    </main>
  );
}
