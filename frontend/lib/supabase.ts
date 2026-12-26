import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export type AuthState =
  | { status: "loading"; accessToken: null; userId: null }
  | { status: "ready"; accessToken: string; userId: string }
  | { status: "stateless"; accessToken: null; userId: null; error?: string };

let clientInstance: SupabaseClient | null | undefined;
let inflightSession: Promise<AuthState> | null = null;

function getSupabaseClient(): SupabaseClient | null {
  if (typeof window === "undefined") return null;
  if (clientInstance !== undefined) return clientInstance;

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim();
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY?.trim();

  if (!url || !anonKey) {
    clientInstance = null;
    return null;
  }

  clientInstance = createClient(url, anonKey, {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: false,
    },
  });
  return clientInstance;
}

function isTokenUsable(expiresAt?: number): boolean {
  if (!expiresAt) return true;
  return expiresAt * 1000 > Date.now() + 30_000;
}

export async function ensureAnonymousSession(): Promise<AuthState> {
  if (inflightSession) return inflightSession;

  const run = async (): Promise<AuthState> => {
    const client = getSupabaseClient();
    if (!client) {
      return { status: "stateless", accessToken: null, userId: null };
    }

    try {
      const { data: existing, error: sessionErr } = await client.auth.getSession();
      if (!sessionErr && existing.session?.access_token && existing.session.user?.id) {
        if (isTokenUsable(existing.session.expires_at)) {
          return {
            status: "ready",
            accessToken: existing.session.access_token,
            userId: existing.session.user.id,
          };
        }
        const { data: refreshed } = await client.auth.refreshSession();
        if (refreshed.session?.access_token && refreshed.session.user?.id) {
          return {
            status: "ready",
            accessToken: refreshed.session.access_token,
            userId: refreshed.session.user.id,
          };
        }
      }

      const { data: created, error: signInErr } = await client.auth.signInAnonymously();
      if (signInErr || !created.session?.access_token || !created.session.user?.id) {
        return {
          status: "stateless",
          accessToken: null,
          userId: null,
          error: signInErr?.message || "Anonymous sign-in unavailable.",
        };
      }

      return {
        status: "ready",
        accessToken: created.session.access_token,
        userId: created.session.user.id,
      };
    } catch (err) {
      return {
        status: "stateless",
        accessToken: null,
        userId: null,
        error: err instanceof Error ? err.message : "Auth initialization failed.",
      };
    }
  };

  // Deduplicate concurrent mount calls in React Strict Mode.
  inflightSession = run().finally(() => {
    inflightSession = null;
  });
  return inflightSession;
}

export async function refreshAnonymousSession(): Promise<string | null> {
  const client = getSupabaseClient();
  if (!client) return null;

  try {
    const { data: refreshed, error } = await client.auth.refreshSession();
    if (!error && refreshed.session?.access_token) {
      return refreshed.session.access_token;
    }

    await client.auth.signOut({ scope: "local" });
    const { data: created, error: signInErr } = await client.auth.signInAnonymously();
    if (signInErr || !created.session?.access_token) {
      return null;
    }
    return created.session.access_token;
  } catch {
    return null;
  }
}
