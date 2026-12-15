import { useEffect, useMemo, useState, type ReactNode } from "react";
import { AuthContext, DemoAuth, guestCurrent, guestEnter, guestLeave, type AuthService, type AuthState, type User } from "../lib/auth";
import { SupabaseAuth } from "../lib/supabaseAuth";

/** Real accounts when the Supabase keys were set at build time; the demo log-in otherwise. */
function defaultService(): AuthService {
  const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
  const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined;
  return url && key ? new SupabaseAuth(url, key) : new DemoAuth();
}

export function AuthProvider({ children, service }: { children: ReactNode; service?: AuthService }) {
  const [auth] = useState<AuthService>(() => service ?? defaultService());
  const [user, setUser] = useState<User | null>(() => auth.current() ?? guestCurrent());
  const [recovering, setRecovering] = useState(false);

  useEffect(() => {
    if (!auth.onChange) return;
    return auth.onChange((u, event) => {
      if (event === "PASSWORD_RECOVERY") setRecovering(true);
      setUser(u ?? guestCurrent());
    });
  }, [auth]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      kind: auth.kind,
      recovering,
      signIn: async (email, password) => {
        guestLeave();
        setUser(await auth.signIn(email, password));
      },
      signOut: async () => {
        guestLeave();
        if (auth.current()) await auth.signOut();
        setUser(null);
      },
      continueAsGuest: () => setUser(guestEnter()),
      signUp: auth.signUp
        ? async (email, password, name) => {
            guestLeave();
            const r = await auth.signUp!(email, password, name);
            if (r.user) setUser(r.user);
            return { confirm: r.confirm };
          }
        : undefined,
      sendReset: auth.sendReset ? (email) => auth.sendReset!(email) : undefined,
      setPassword: auth.setPassword
        ? async (password) => {
            await auth.setPassword!(password);
            setRecovering(false);
            setUser(auth.current());
          }
        : undefined,
    }),
    [auth, user, recovering],
  );
  return <AuthContext value={value}>{children}</AuthContext>;
}
