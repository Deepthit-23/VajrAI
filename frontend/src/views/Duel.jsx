import { useCallback, useEffect, useRef, useState } from "react";
import { errorText, getDuel } from "../api/client";
import { CATEGORY, duration, featureLabel, featureValue, isHeld, money, when } from "../lib/format";

const ROUNDS = 8;

export default function Duel({ onOpen }) {
  const [deck, setDeck] = useState([]);
  const [answers, setAnswers] = useState([]); // true = said fraud
  const [shown, setShown] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);

  const deal = useCallback(() => {
    setError("");
    getDuel(ROUNDS)
      .then((cards) => {
        setDeck(cards);
        setAnswers([]);
        setShown(false);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    deal();
  }, [deal]);

  const round = shown ? answers.length - 1 : answers.length;
  const card = deck[round];
  const finished = deck.length > 0 && round >= deck.length;

  const answer = useCallback((saysFraud) => {
    if (!card || shown) return;
    setAnswers((a) => [...a, saysFraud]);
    setShown(true);
  }, [card, shown]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
      const key = e.key.toLowerCase();
      if (key === "f") answer(true);
      if (key === "g") answer(false);
      if (key === "n" && shown) setShown(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [answer, shown]);

  const you = answers.filter((a, i) => a === deck[i].is_fraud).length;
  const ai = answers.filter((_, i) => isHeld(deck[i].risk_level) === deck[i].is_fraud).length;

  return (
    <div className="page duel">
      <div className="page-head">
        <div>
          <h1>Can you spot fraud better than VajrAI?</h1>
          <p>{ROUNDS} payments from the test set, about half of them fraud. You see what the model sees.</p>
        </div>
        <dl className="score">
          <div><dt>You</dt><dd>{you}</dd></div>
          <div><dt>VajrAI</dt><dd>{ai}</dd></div>
        </dl>
      </div>

      {error && (
        <p className="notice" role="alert">
          <span>{error}</span>
          <button type="button" className="btn small" onClick={deal}>Try again</button>
        </p>
      )}

      <ol className="rounds" aria-label="Rounds">
        {deck.map((t, i) => {
          const answered = i < answers.length;
          return (
            <li key={t.id + i} className={i === round ? "now" : ""}>
              <i className={answered ? (answers[i] === t.is_fraud ? "right" : "wrong") : ""} title="You" />
              <i className={answered ? (isHeld(t.risk_level) === t.is_fraud ? "right" : "wrong") : ""} title="VajrAI" />
            </li>
          );
        })}
      </ol>

      {finished && (
        <div className="duel-end" role="status">
          <h2>{you > ai ? "You won" : you === ai ? "A draw" : "VajrAI won"}, {you} to {ai}</h2>
          <p>
            {you > ai
              ? "That does happen: the model misses about 1 in 6 frauds. It also reads thousands of payments while you read one."
              : "It made each of those calls in a few thousandths of a second, and it never gets tired."}
          </p>
          <div className="row">
            <button type="button" className="btn primary" onClick={deal}>New round</button>
          </div>
        </div>
      )}

      {card && !finished && (
        <div className="duel-grid">
          <article className="slip">
            <header>
              <span>Payment {round + 1} of {deck.length}</span>
              <span>{when(card.timestamp)}</span>
            </header>
            <b className="slip-amount">{money(card.amount)}</b>
            <p>{CATEGORY[card.merchant_category]}, {card.merchant}</p>
            <dl>
              <div><dt>This customer usually spends</dt><dd>{money(card.amount / Math.max(card.amount_to_avg_ratio_30d, 0.0001), 0)}</dd></div>
              <div><dt>Last payment before this</dt><dd>{duration(card.time_delta_seconds)} ago</dd></div>
              <div><dt>Payments this hour, with this one</dt><dd>{card.txn_count_1h}</dd></div>
              <div><dt>Customer</dt><dd>{card.gender}, {card.age}, {card.city}, {card.state}</dd></div>
              <div><dt>Distance to the merchant</dt><dd>{Math.round(card.distance_km)} km</dd></div>
            </dl>
            {shown && (
              <span className={`stamp ${card.is_fraud ? "fraud" : "genuine"}`}>{card.is_fraud ? "Fraud" : "Genuine"}</span>
            )}
          </article>

          {!shown ? (
            <div className="duel-choice">
              <h2>What is it?</h2>
              <button type="button" className="btn danger big" onClick={() => answer(true)}>Fraud <kbd>F</kbd></button>
              <button type="button" className="btn safe big" onClick={() => answer(false)}>Genuine <kbd>G</kbd></button>
            </div>
          ) : (
            <div className="duel-choice" role="status">
              <h2>{answers[round] === card.is_fraud ? "You got it right" : "You got it wrong"}</h2>
              <p>
                VajrAI scored it <b>{Math.round(card.risk_score)}, {card.risk_level}</b> and{" "}
                {isHeld(card.risk_level) ? "held it" : "let it through"}.{" "}
                {isHeld(card.risk_level) === card.is_fraud ? "It was right." : "It was wrong."}
              </p>
              <ul className="why">
                {card.top_drivers.slice(0, 3).map((d) => (
                  <li key={d.feature}>
                    {featureLabel(d.feature)} ({featureValue(d.feature, d.value)}) made it look{" "}
                    {d.impact > 0 ? "more suspicious" : "safer"}
                  </li>
                ))}
              </ul>
              <div className="row">
                <button type="button" className="btn primary big" onClick={() => setShown(false)}>
                  {round + 1 === deck.length ? "See the result" : "Next payment"} <kbd>N</kbd>
                </button>
                <button type="button" className="btn" onClick={() => onOpen(card)}>Open case file</button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
