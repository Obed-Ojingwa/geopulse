import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { apiFetch, ApiError } from "./api";
import type { CurrentUser } from "./types";

const TOKEN_KEY = "geopulse-local-access-token";
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL as string | undefined;
const supabaseKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
const supabase: SupabaseClient | null =
  supabaseUrl && supabaseKey ? createClient(supabaseUrl, supabaseKey) : null;

interface AuthContextValue {
  user: CurrentUser | null;
  token: string | null;
  ready: boolean;
  error: string | null;
  localMode: boolean;
  signIn: (email: string, password: string) => Promise<{ confirmation: boolean }>;
  signUp: (email: string, password: string) => Promise<{ confirmation: boolean }>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const applyToken = (nextToken: string | null) => {
      if (!active) return;
      setToken(nextToken);
      if (!supabase) {
        if (nextToken) localStorage.setItem(TOKEN_KEY, nextToken);
        else localStorage.removeItem(TOKEN_KEY);
      }
    };

    if (supabase) {
      const { data } = supabase.auth.onAuthStateChange((_event, session) => {
        applyToken(session?.access_token ?? null);
      });
      void supabase.auth
        .getSession()
        .then(({ data: sessionData, error: sessionError }) => {
          if (sessionError) throw sessionError;
          applyToken(sessionData.session?.access_token ?? null);
        })
        .catch((cause: unknown) => {
          if (active) setError(cause instanceof Error ? cause.message : "Could not restore your session.");
        })
        .finally(() => {
          if (active) setReady(true);
        });
      return () => {
        active = false;
        data.subscription.unsubscribe();
      };
    }

    applyToken(localStorage.getItem(TOKEN_KEY));
    setReady(true);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setUser(null);
    setError(null);
    if (!token) return;
    void apiFetch<CurrentUser>("/me", token)
      .then((profile) => {
        if (active) setUser(profile);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof ApiError && cause.status === 401) {
          if (supabase) void supabase.auth.signOut();
          else localStorage.removeItem(TOKEN_KEY);
          setToken(null);
        }
        setError(cause instanceof Error ? cause.message : "Could not load your account.");
      });
    return () => {
      active = false;
    };
  }, [token]);

  async function signIn(email: string, password: string) {
    if (supabase) {
      const { data, error: authError } = await supabase.auth.signInWithPassword({ email, password });
      if (authError) throw authError;
      return { confirmation: !data.session };
    }
    const result = await apiFetch<{ access_token: string }>("/auth/dev-login", undefined, {
      method: "POST",
      body: JSON.stringify({ email }),
    });
    localStorage.setItem(TOKEN_KEY, result.access_token);
    setToken(result.access_token);
    return { confirmation: false };
  }

  async function signUp(email: string, password: string) {
    if (!supabase) return signIn(email, password);
    const { data, error: authError } = await supabase.auth.signUp({ email, password });
    if (authError) throw authError;
    return { confirmation: !data.session };
  }

  async function signOut() {
    if (supabase) {
      const { error: authError } = await supabase.auth.signOut();
      if (authError) throw authError;
    } else {
      localStorage.removeItem(TOKEN_KEY);
      setToken(null);
      setUser(null);
    }
  }

  const value = useMemo(
    () => ({ user, token, ready, error, localMode: !supabase, signIn, signUp, signOut }),
    [user, token, ready, error],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
