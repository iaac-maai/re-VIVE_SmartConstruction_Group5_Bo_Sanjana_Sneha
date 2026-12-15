import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { motion } from "motion/react";
import { DEMO_PEOPLE, GUEST, demoEmail, useAuth } from "../lib/auth";
import { RECORDED_STROKE } from "../lib/recordedStroke";

export default function Login() {
  const { user, signIn, kind } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/dashboard";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={from} replace />;

  const enter = async (mail: string, pass: string) => {
    setBusy(true);
    setError(null);
    try {
      await signIn(mail, pass);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Log-in failed.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void enter(email, password);
  };

  return (
    <div className="auth">
      <div className="tone-cobalt">
        <h1 className="giant auth-giant">
          Draw it.
          <br />
          Redraw it.
        </h1>
        <svg className="stroke" viewBox={`0 0 ${RECORDED_STROKE.width} ${RECORDED_STROKE.height}`} aria-hidden="true">
          <motion.path d={RECORDED_STROKE.d} fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 2.2, ease: "easeInOut" }} />
        </svg>
        <p className="say">Your drawings, their simulations and robot files, in one place.</p>
      </div>
      <div className="form-side tone-white">
        <form className="form-line" style={{ maxWidth: 440 }} onSubmit={submit} noValidate>
          <h2 className="sec-h">Log in.</h2>
          {kind === "demo" && (
            <div className="demo-people">
              <p className="caption">One tap for the group:</p>
              <div className="topics">
                {DEMO_PEOPLE.map((n) => (
                  <button key={n} type="button" disabled={busy} onClick={() => void enter(demoEmail(n), "demo")}>
                    {n}
                  </button>
                ))}
              </div>
              <p className="caption">Or with your own email:</p>
            </div>
          )}
          <label className="field">
            <span>Email</span>
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="name@students.iaac.net" required />
          </label>
          <label className="field">
            <span>Password</span>
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="Your password" required />
          </label>
          {error && (
            <p className="note bad" role="alert">
              {error}
            </p>
          )}
          <div className="row">
            <button className="pill primary" type="submit" disabled={busy}>
              {busy ? "Logging in…" : "Log in"} <span aria-hidden="true">✳</span>
            </button>
          </div>
          <div className="guest-way">
            <span className="caption">Just looking?</span>
            <button type="button" className="linkish" disabled={busy} onClick={() => void enter(demoEmail(GUEST), "guest")}>
              Continue as guest
            </button>
          </div>
          {kind === "demo" && <p className="caption">Demo log-in: nothing is checked, stored or sent. Drawings stay in this browser.</p>}
        </form>
      </div>
    </div>
  );
}
