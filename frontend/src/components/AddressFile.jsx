import { btc, dayTime, money, num, short } from "../lib/format";
import { Level } from "./CaseFile";

// One Bitcoin address: is it on a list, and what has it been doing?
export default function AddressFile({ item, onClose, onCheck }) {
  return (
    <article className="casefile">
      <header>
        <div>
          <h2 className="address-title">{item.watchlist ? "On a watchlist" : "Not on a watchlist"}</h2>
          <p className="txid">{item.address}</p>
        </div>
        <button type="button" className="close" aria-label="Close" onClick={onClose}>×</button>
      </header>
      <p className={`truth ${item.watchlist ? "wrong" : "right"}`}>
        {item.watchlist || "Not among the sanctioned or ransomware addresses we hold. That alone does not prove it is safe."}
      </p>
      <dl className="address-facts">
        <div><dt>Payments</dt><dd>{num(item.payments)}</dd></div>
        <div><dt>Received in total</dt><dd>{btc(item.received_btc)}</dd></div>
        <div><dt>Holds now</dt><dd>{btc(item.balance_btc)}{item.balance_usd !== null && <small>{money(item.balance_usd, 0)}</small>}</dd></div>
      </dl>
      <section>
        <h3>Latest payments</h3>
        <ul className="ledger">
          {item.recent.map((r) => (
            <li key={r.txid}>
              <button type="button" onClick={() => onCheck(r.txid)}>
                <span>{r.time ? dayTime(r.time) : "Not yet in a block"}<small>{short(r.txid)}</small></span>
                <b>{r.btc >= 0 ? "+" : "−"}{btc(Math.abs(r.btc))}</b>
                <Level level={r.risk_level} />
              </button>
            </li>
          ))}
        </ul>
      </section>
      <a className="btn small" href={`https://blockstream.info/address/${item.address}`} target="_blank" rel="noreferrer">Open on the public ledger</a>
    </article>
  );
}
