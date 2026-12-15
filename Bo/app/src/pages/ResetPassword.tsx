import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../lib/auth";

/** Where the "choose a new password" email link lands. Supabase signs the user in from the link first. */
export default function ResetPassword() {
  const { user, recovering, setPassword } = useAuth();
  const navigate = useNavigate();
  const [password, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = !!setPassword && (recovering || (user && !user.email.endsWith("@revive.demo")));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!setPassword) return;
    setError(null);
    if (password.length < 8) return setError("Use at least 8 characters for the password.");
    if (password !== again) return setError("The two passwords are not the same.");
    setBusy(true);
    try {
      await setPassword(password);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't save the password. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="wrap app-page" style={{ maxWidth: 560 }}>
      <form className="form-line" onSubmit={(e) => void submit(e)} noValidate>
        <h1 className="sec-h">Choose a new password.</h1>
        {!ready ? (
          <>
            <p className="caption">Open this page from the link in the reset email. If the link is older than an hour, ask for a new one.</p>
            <div className="row">
              <Link className="pill primary" to="/login">
                Back to log in
              </Link>
            </div>
          </>
        ) : (
          <>
            <label className="field">
              <span>New password</span>
              <input className="input" type="password" value={password} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" placeholder="At least 8 characters" required />
            </label>
            <label className="field">
              <span>Once more</span>
              <input className="input" type="password" value={again} onChange={(e) => setAgain(e.target.value)} autoComplete="new-password" placeholder="The same password" required />
            </label>
            {error && (
              <p className="note bad" role="alert">
                {error}
              </p>
            )}
            <div className="row">
              <button className="pill primary" type="submit" disabled={busy}>
                {busy ? "Saving…" : "Save the new password"} <span aria-hidden="true">✳</span>
              </button>
            </div>
          </>
        )}
      </form>
    </section>
  );
}
