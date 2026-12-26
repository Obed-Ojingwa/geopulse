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
      <section aria-label="GeoPulse platform overview" className="login-visual">
        <div className="login-visual-top">
          <Link aria-label="GeoPulse home" className="login-brand" to="/">
            <img alt="" src="/pulse.svg" />
            <span>GEOPULSE</span>
          </Link>
          <span className="login-brand-note">EARTH OBSERVATION, MADE PRACTICAL</span>
        </div>
        <div className="login-visual-main">
          <div className="login-hero-row">
            <div className="login-visual-copy">
              <p className="eyebrow">SATELLITE INSIGHTS, MADE CLEAR</p>
              <h1>See change.<br /><em>Understand place.</em></h1>
              <p>Turn satellite observations into a clearer picture of your land, over time.</p>
            </div>
            <div aria-hidden="true" className="login-globe-stage">
              <div className="login-globe-orbit login-globe-orbit-back" />
              <div className="login-globe">
                <span className="login-globe-longitude" />
                <span className="login-globe-latitude login-globe-latitude-top" />
                <span className="login-globe-latitude login-globe-latitude-bottom" />
                <span className="login-globe-land" />
                <span className="login-globe-point" />
              </div>
              <div className="login-globe-orbit login-globe-orbit-front" />
              <div className="login-globe-satellite"><span /></div>
              <div className="login-globe-label"><span /> AREA OBSERVATIONS</div>
            </div>
          </div>
          <div aria-label="GeoPulse benefits" className="login-benefits">
            <article className="login-benefit">
              <span aria-hidden="true" className="login-benefit-icon">
                <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M12 8v4l2.5 1.5" /></svg>
              </span>
              <h2>Observe change</h2>
              <p>Track land signals through time.</p>
            </article>
            <article className="login-benefit">
              <span aria-hidden="true" className="login-benefit-icon">
                <svg viewBox="0 0 24 24"><path d="M4 19.5h16M6.5 16V11M12 16V5M17.5 16V8" /><path d="m5 8 5-3 5 2 4-4" /></svg>
              </span>
              <h2>Ground every insight</h2>
              <p>Explore trends within your areas.</p>
            </article>
            <article className="login-benefit">
              <span aria-hidden="true" className="login-benefit-icon">
                <svg viewBox="0 0 24 24"><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" /><circle cx="12" cy="10" r="2.2" /></svg>
              </span>
              <h2>Decide with context</h2>
              <p>Bring maps and analysis together.</p>
            </article>
          </div>
        </div>
        <div className="login-visual-footer">
          <span className="orbit-line" aria-hidden="true" />
          <span>Sentinel-2 · Earth Search · PostGIS</span>
        </div>
      </section>
      <section className="login-form-side">
        <div className="login-form-wrap">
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
