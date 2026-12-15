import { Link } from "react-router";

export default function NotFound() {
  return (
    <section className="tone-neon giant-hero notfound">
      <h1 className="giant">404</h1>
      <div className="wrap giant-foot">
        <Link className="pill primary" to="/">
          Back to the start <span aria-hidden="true">✳</span>
        </Link>
        <p className="say">This page was never drawn.</p>
      </div>
    </section>
  );
}
