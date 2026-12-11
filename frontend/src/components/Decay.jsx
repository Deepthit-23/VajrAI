import { useEffect, useState } from "react";
import { getDecay } from "../api/client";
import { num } from "../lib/format";

const CHANGE = 43; // the period in which results collapse

// Why the live page does not use a trained model: it stopped working.
export default function Decay() {
  const [data, setData] = useState(null);
  useEffect(() => {
    getDecay().then(setData).catch(() => {});
  }, []);
  if (!data) return null;
  const early = data.periods.filter((p) => p.period < CHANGE);
  const late = data.periods.filter((p) => p.period >= CHANGE);
  const sum = (rows, key) => rows.reduce((s, r) => s + r[key], 0);
  const part = (rows) => `${num(sum(rows, "caught"))} of ${num(sum(rows, "illicit"))}`;
  return (
    <section className="panel decay">
      <div>
        <p className="test-name">Test 2: real Bitcoin payments</p>
        <h2>We trained a model on Bitcoin, and rejected it</h2>
        <p>
          It learned from {num(data.train_payments)} real payments labelled criminal or legitimate (the Elliptic++
          dataset). For the next {early.length} periods it caught {part(early)} criminal payments. After that,
          criminals&apos; habits changed and it caught only {part(late)}.
        </p>
        <p>
          So the live page relies on watchlists, unusual size or shape, and known laundering patterns. None of
          those depend on old labels.
        </p>
      </div>
      <figure>
        <figcaption>Share of criminal payments caught, in each later period of about two weeks. Period 46 had only 2 to find.</figcaption>
        <div className="decay-bars">
          {data.periods.map((p) => (
            <div key={p.period} title={`Period ${p.period}: ${p.caught} of ${p.illicit} caught`}>
              <span>
                <i className={p.period >= CHANGE ? "late" : ""} style={{ height: `${Math.max(1, (p.caught / p.illicit) * 100)}%` }} />
              </span>
              <small>{p.period}</small>
            </div>
          ))}
        </div>
      </figure>
    </section>
  );
}
