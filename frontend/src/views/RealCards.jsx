import { useEffect, useState } from "react";
import { errorText, getCard, getCards } from "../api/client";
import CardScatter from "../components/CardScatter";
import { Drivers } from "../components/CaseFile";
import { num } from "../lib/format";

const euro = (v, digits = 0) => Number(v || 0).toLocaleString("en-IE", {
  style: "currency", currency: "EUR", minimumFractionDigits: digits, maximumFractionDigits: digits,
});

export default function RealCards() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [line, setLine] = useState(50);
  const [card, setCard] = useState(null);

  const select = (id) => getCard(id)
    .then((c) => { setCard(c); setError(""); })
    .catch((err) => setError(errorText(err)));
  const load = () => {
    setError("");
    getCards().then((d) => {
      setData(d);
      setLine(d.summary.line);
      // Open on the largest fraud that was caught.
      const first = d.payments
        .filter((p) => p.fraud && p.score >= d.summary.line)
        .sort((a, b) => b.amount - a.amount)[0];
      if (first) select(first.id);
    }).catch((err) => setError(errorText(err)));
  };
  useEffect(load, []);

  if (!data) {
    return (
      <div className="page">
        <h1>Real card payments</h1>
        <p className="notice" role="status">
          <span>{error || "Loading real card payments…"}</span>
          {error && <button type="button" className="btn small" onClick={load}>Try again</button>}
        </p>
      </div>
    );
  }
  const s = data.summary;
  const here = data.curve[line - 1];
  const held = card && card.score >= line;

  return (
    <div>
      <section className="stage proof-top">
        <div className="proof-inner">
          <h1>
            {here.frauds} of {s.frauds} real card frauds held, with {here.false_alarms} false{" "}
            {here.false_alarms === 1 ? "alarm" : "alarms"}
          </h1>
          <p>
            Real purchases by European cardholders over two days in September 2013, labelled by their bank. The
            model learned from {num(s.train)} earlier payments, then judged these {num(s.test)} later ones it
            had never seen.
          </p>
          <CardScatter
            payments={data.payments} from={s.hours_from} to={s.hours_to} line={line} setLine={setLine}
            selected={card?.id} onSelect={select}
          />
          <ul className="legend">
            <li><i className="gem" /><span>Fraud, held</span></li>
            <li><i className="gem open" /><span>Fraud, missed</span></li>
            <li><i className="dot alarm-dot" /><span>Genuine, held by mistake</span></li>
            <li><i className="dot" /><span>Genuine, let through</span></li>
          </ul>
        </div>
      </section>

      <div className="page cards-grid">
        <section className="panel">
          <h2>Move the line</h2>
          <label className="slider">
            <span>Hold payments scoring at least<b>{line}</b></span>
            <input type="range" min="1" max="99" value={line} onChange={(e) => setLine(Number(e.target.value))} />
          </label>
          <dl className="cards-facts">
            <div><dt>Fraud money held</dt><dd>{euro(here.fraud_eur)}<small>of {euro(s.fraud_eur)}</small></dd></div>
            <div><dt>Frauds missed</dt><dd>{s.frauds - here.frauds}</dd></div>
            <div><dt>Genuine customers disturbed</dt><dd>{here.false_alarms}<small>of {num(s.genuine)}</small></dd></div>
          </dl>
          {line !== s.line && (
            <button type="button" className="btn small" onClick={() => setLine(s.line)}>Back to {s.line}</button>
          )}
          <p className="muted">
            {s.line} was chosen on separate payments before this test. The chart shows every fraud, every payment
            scoring 1 or more, and 1,500 random others. The figures count all {num(s.test)}.
          </p>
        </section>

        <section className="panel">
          {card ? (
            <>
              <h2>{euro(card.amount, 2)}, scored {card.score.toFixed(card.score < 10 || card.score > 99 ? 1 : 0)}</h2>
              <p className={`truth ${held === card.fraud ? "right" : "wrong"}`}>
                {held ? "We held it. " : "We let it through. "}
                The bank says it was <b>{card.fraud ? "fraud" : "genuine"}</b>.
              </p>
              <Drivers drivers={card.drivers} />
              <p className="muted">
                V1 to V28 are details the bank disguised to protect its customers. The model uses them, but
                nobody outside the bank can name them.
              </p>
            </>
          ) : <p className="empty">Choose a payment on the chart.</p>}
          {error && <p className="error" role="alert">{error}</p>}
        </section>
      </div>
    </div>
  );
}
