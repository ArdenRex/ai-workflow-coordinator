import { useEffect } from "react";
import { DOCS } from "../legal/content";
import { LEGAL, legalProblems } from "../legal/config";

// B1: public Privacy Policy and Terms of Service. They work signed out (an account is not needed to read them).
export default function LegalPage({ kind }) {
  const doc = DOCS[kind] || DOCS.privacy;
  useEffect(() => { document.title = `${doc.title} · ${LEGAL.product}`; }, [doc.title]);
  const problems = process.env.NODE_ENV === "production" ? [] : legalProblems();
  return (
    <div className="legal-wrap">
      <article className="legal-card" aria-labelledby="legal-title">
        <div className="brand">{LEGAL.product}</div>
        <nav className="legal-nav" aria-label="Legal"><a href="/">← Back to the app</a>
          <a href="/privacy" aria-current={kind === "privacy" ? "page" : undefined}>Privacy Policy</a>
          <a href="/terms" aria-current={kind === "terms" ? "page" : undefined}>Terms of Service</a></nav>
        <h1 id="legal-title">{doc.title}</h1>
        <p className="hint">Last updated {LEGAL.updated}</p>
        {problems.map((p) => <div className="msg err" role="alert" key={p}>{p}</div>)}
        {doc.sections(LEGAL).map((s) => (
          <section key={s.id} id={s.id}>
            <h2>{s.title}</h2>
            {s.body.map((b, i) => (typeof b === "string" ? <p key={i}>{b}</p> : <ul key={i}>{b.list.map((x, j) => <li key={j}>{x}</li>)}</ul>))}
          </section>))}
      </article>
    </div>
  );
}
