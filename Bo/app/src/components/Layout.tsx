import { MotionConfig } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useAuth } from "../lib/auth";
import { LogoSlot } from "./LogoSlot";
import { PixelLife } from "./pixel/PixelLife";
import { PixelTransition } from "./pixel/PixelTransition";

/** Public pages in reading order: what it is, how to use it, who made it, how to tell us what you think. */
const NAV = [
  { to: "/guide", label: "Guideline" },
  { to: "/about", label: "About" },
  { to: "/feedback", label: "Feedback" },
];

export function Layout() {
  const { user, signOut } = useAuth();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  // the log-in page shows only the logo: one question, no menu
  const bare = location.pathname === "/login" || location.pathname === "/reset-password";
  const [scrolled, setScrolled] = useState(false);
  const header = useRef<HTMLElement>(null);
  // the bar takes the tone of the section passing under it, so the logo can follow:
  // cobalt on white, white on cobalt, neon on black
  const [tone, setTone] = useState<Tone>("white");

  useEffect(() => {
    let raf = 0;
    const on = () => {
      setScrolled((document.scrollingElement?.scrollTop ?? window.scrollY) > 8 || window.scrollY > 8);
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => setTone(toneUnder(header.current)));
    };
    on();
    const late = window.setTimeout(on, 120); // after the new page has mounted
    // capture: hear any scroller, also when the page runs inside a frame that scrolls an inner element
    document.addEventListener("scroll", on, { passive: true, capture: true });
    window.addEventListener("resize", on);
    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(late);
      document.removeEventListener("scroll", on, { capture: true });
      window.removeEventListener("resize", on);
    };
  }, [location.pathname]);

  // a new page starts at its top, with the mobile menu closed
  const [path, setPath] = useState(location.pathname);
  if (path !== location.pathname) {
    setPath(location.pathname);
    setOpen(false);
  }
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <MotionConfig reducedMotion="user">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header ref={header} className={`site-header tone-${open ? "white" : tone}${scrolled ? " scrolled" : ""}${bare ? " bare" : ""}`}>
        <div className="wrap">
          <LogoSlot />
          <button
            className="pill small nav-toggle"
            aria-expanded={open}
            aria-controls="site-nav"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? "Close" : "Menu"}
          </button>
          <nav id="site-nav" className={`site-nav${open ? " open" : ""}`} aria-label="Main">
            {user && (
              <NavLink className="navlink" to="/dashboard">
                Dashboard
              </NavLink>
            )}
            {NAV.map((n) => (
              <NavLink key={n.to} className="navlink" to={n.to}>
                {n.label}
              </NavLink>
            ))}
            {user ? (
              <Me name={user.name} email={user.email} onSignOut={() => void signOut()} />
            ) : (
              <NavLink className="navlink" to="/login">
                Log in
              </NavLink>
            )}
          </nav>
        </div>
      </header>
      {/* page changes play in pixels (PixelTransition), not as a fade */}
      <main id="main" key={location.pathname.split("/").slice(0, 3).join("/")} className="site-main">
        <Outlet />
      </main>
      <PixelTransition />
      <PixelLife />
      <footer className="site-footer tone-black">
        <div className="wrap">
          <div className="footer-grid">
            <div className="stack">
              <p className="d-l">Draw it. Redraw it.</p>
              <p className="body-2">A photo of a drawing in, a robot that draws it the way a hand would.</p>
            </div>
            <div className="stack-s">
              <span className="foot-h">Workflow</span>
              <ul>
                <li><Link to={user ? "/new" : "/login"}>01 Upload</Link></li>
                <li><Link to="/guide#hand">02 Hand simulation</Link></li>
                <li><Link to="/guide#robot">03 Robot simulation</Link></li>
                <li><Link to="/guide#review">04 Review</Link></li>
                <li><Link to="/guide#export">05 Export</Link></li>
              </ul>
            </div>
            <div className="stack-s">
              <span className="foot-h">Project</span>
              <ul>
                <li><Link to="/guide">Guideline</Link></li>
                <li><Link to="/about">About</Link></li>
                <li><Link to="/feedback">Feedback</Link></li>
              </ul>
            </div>
            <div className="stack-s">
              <span className="foot-h">Account</span>
              <ul>
                {user ? (
                  <>
                    <li><Link to="/dashboard">Dashboard</Link></li>
                    <li><Link to="/new">Upload a new drawing</Link></li>
                  </>
                ) : (
                  <li><Link to="/login">Log in</Link></li>
                )}
              </ul>
            </div>
          </div>
          <div className="footer-base">
            <span className="caption">re:VIVE · IAAC Smart Construction</span>
            <span className="caption">Barcelona · 2026</span>
          </div>
        </div>
      </footer>
    </MotionConfig>
  );
}

type Tone = "white" | "grey" | "cobalt" | "black" | "neon";

/**
 * The tone of the page section at the header bar's lower edge (white if none). Found by
 * position, not by hit-testing, so overlays (the pixel cursor, a host frame's layers) can't hide it.
 */
function toneUnder(bar: HTMLElement | null): Tone {
  if (!bar) return "white";
  const r = bar.getBoundingClientRect();
  // just below the bar: anchor jumps stop 16 px short of a section (scroll-padding), so the bar
  // matches the section you land on, not the last strip of the one before
  const y = r.bottom + 20;
  let best: Element | null = null;
  for (const el of document.querySelectorAll('#main [class*="tone-"], .site-footer')) {
    const b = el.getBoundingClientRect();
    if (b.top <= y && b.bottom > y && b.width > 0) best = el; // the innermost (last) one wins
  }
  const m = best?.className.toString().match(/\btone-(white|grey|cobalt|black|neon)\b/);
  return (m?.[1] as Tone | undefined) ?? "white";
}

/** Signed in: your name stays in the bar, so it's clear whose drawings these are; log out sits under it. */
function Me({ name, email, onSignOut }: { name: string; email: string; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div className="me" ref={box}>
      <button className="pill small me-btn" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)}>
        <span className="me-dot" aria-hidden="true">
          {name.charAt(0).toUpperCase()}
        </span>
        {name} <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="me-menu" role="menu">
          <span className="who">Logged in as {email}</span>
          <Link role="menuitem" to="/dashboard" onClick={() => setOpen(false)}>
            Your drawings
          </Link>
          <button role="menuitem" onClick={onSignOut}>
            Log out
          </button>
        </div>
      )}
    </div>
  );
}
