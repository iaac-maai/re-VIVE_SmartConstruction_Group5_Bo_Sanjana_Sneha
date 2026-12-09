import { useMemo, useState, type ReactNode } from "react";
import { AuthContext, DemoAuth, type AuthService, type AuthState, type User } from "../lib/auth";

export function AuthProvider({ children, service }: { children: ReactNode; service?: AuthService }) {
  const [auth] = useState<AuthService>(() => service ?? new DemoAuth());
  const [user, setUser] = useState<User | null>(() => auth.current());
  const value = useMemo<AuthState>(
    () => ({
      user,
      kind: auth.kind,
      signIn: async (email, password) => setUser(await auth.signIn(email, password)),
      signOut: async () => {
        await auth.signOut();
        setUser(null);
      },
    }),
    [auth, user],
  );
  return <AuthContext value={value}>{children}</AuthContext>;
}
