import { lazy, Suspense, useState } from "react";
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import ApiStatus from "./components/ApiStatus";
import { useAuth } from "./lib/auth";

const AoiDetailPage = lazy(() => import("./pages/AoiDetailPage"));
const ApiKeysPage = lazy(() => import("./pages/ApiKeysPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));

function LoadingScreen() {
  return <main className="app-loading"><img alt="" src="/pulse.svg" /><span className="spinner" /><p>Opening your workspace…</p></main>;
}

function ProtectedRoute() {
  const { ready, token } = useAuth();
  const location = useLocation();
  if (!ready) return <LoadingScreen />;
  if (!token) return <Navigate to="/login" replace state={{ from: location }} />;
  return <Outlet />;
}

function AppShell() {
  const { user, error, signOut } = useAuth();
  const [signOutError, setSignOutError] = useState<string | null>(null);

  async function logout() {
    setSignOutError(null);
    try {
      await signOut();
    } catch (cause) {
      setSignOutError(cause instanceof Error ? cause.message : "Could not sign out.");
    }
  }

  return (
    <div className="app-frame">
      <aside className="sidebar">
        <Link className="brand" to="/">
          <img alt="" src="/pulse.svg" />
          <span>GeoPulse<small>Satellite insights</small></span>
        </Link>
        <p className="nav-label">WORKSPACE</p>
        <nav aria-label="Main navigation" className="main-nav">
          <NavLink end to="/"><span className="nav-icon" aria-hidden="true">⌖</span>Areas</NavLink>
          <NavLink to="/keys"><span className="nav-icon" aria-hidden="true">⌑</span>API keys</NavLink>
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-help"><span className="help-mark" aria-hidden="true">i</span><div><strong>Need a hand?</strong><a href={`${import.meta.env.VITE_API_URL || "http://localhost:8000"}/docs`} rel="noreferrer" target="_blank">Browse the API docs</a></div></div>
          <div className="profile-row">
            <span className="avatar" aria-hidden="true">{(user?.email?.[0] || "G").toUpperCase()}</span>
            <span className="profile-email" title={user?.email || "Workspace account"}>{user?.email || "Workspace account"}</span>
            <button className="profile-logout" onClick={() => void logout()} type="button">Sign out</button>
          </div>
        </div>
      </aside>
      <div className="app-main">
        <header className="mobile-topbar">
          <Link className="mobile-brand" to="/"><img alt="" src="/pulse.svg" /> GeoPulse</Link>
          <nav aria-label="Main navigation"><NavLink end to="/">Areas</NavLink><NavLink to="/keys">API keys</NavLink><button onClick={() => void logout()} type="button">Sign out</button></nav>
        </header>
        <ApiStatus />
        {(error || signOutError) && <div className="session-warning" role="status">{signOutError || `Account status: ${error}`}</div>}
        <Outlet />
        <footer className="app-footer"><span>GeoPulse · Satellite insights for changing places</span><span>Contains modified Copernicus Sentinel data</span></footer>
      </div>
    </div>
  );
}

export default function App() {
  const { ready, token } = useAuth();
  return (
    <Suspense fallback={<LoadingScreen />}>
      <Routes>
        <Route path="/login" element={ready && token ? <Navigate to="/" replace /> : <LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="aois/:aoiId" element={<AoiDetailPage />} />
            <Route path="keys" element={<ApiKeysPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
