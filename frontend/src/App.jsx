import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { checkLedger, errorText, getAlerts, getLabInput } from "./api/client";
import AddressFile from "./components/AddressFile";
import CaseFile from "./components/CaseFile";
import LiveFile from "./components/LiveFile";
import ScoreForm from "./components/ScoreForm";
import { money, toLabInput } from "./lib/format";
import useLive from "./lib/useLive";
import useReplay from "./lib/useReplay";
import Cases from "./views/Cases";
import Duel from "./views/Duel";
import Live from "./views/Live";
import Proof from "./views/Proof";
import RealCards from "./views/RealCards";
import Storm from "./views/Storm";
import Terrain, { START } from "./views/Terrain";
import Thief from "./views/Thief";

const MAIN = {
  live: "Live payments",
  cases: "Review desk",
  cards: "Real card test",
  proof: "Evidence",
};
// Built on simulated card data, so they are kept apart from the real thing.
const SIMULATIONS = {
  storm: "Replay map",
  terrain: "Risk terrain",
  thief: "Play the thief",
  duel: "You vs VajrAI",
};
const VIEWS = { ...MAIN, ...SIMULATIONS };

// The guided demo: what to show, and one line to say about it.
const TOUR = [
  ["live", "These are real payments on the Bitcoin network, this second. Open any dot, then look it up on the public ledger to confirm it exists."],
  ["live", "Now a known crime: press Colonial Pipeline ransom. We fetch it from the ledger and recognise who received the money."],
  ["cases", "Anything serious is saved here by itself. An analyst reads the reasons, then marks it suspicious or clears it."],
  ["cards", "Real card payments from European cardholders, where the truth is known. Drag the yellow line to trade missed frauds against false alarms."],
  ["proof", "What we measured, including a model we rejected because it stopped working when criminals changed their habits."],
  ["terrain", "One simulation, to show how the card model thinks: change a payment and watch its risk move."],
];

const readView = () => {
  const name = window.location.hash.replace(/^#\/?/, "");
  return VIEWS[name] ? name : "live";
};

// A native <dialog>: it traps focus and closes with Esc by itself.
function Dialog({ className, onClose, label, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el.open) el.showModal();
  }, []);
  return (
    <dialog
      ref={ref} className={className} aria-label={label}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onMouseDown={(e) => { if (e.target === ref.current) onClose(); }}
    >
      {children}
    </dialog>
  );
}

function Finder({ commands, onClose }) {
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const q = query.trim().toLowerCase();
  const found = commands.filter((c) => `${c.name} ${c.hint || ""}`.toLowerCase().includes(q)).slice(0, 9);
  const run = (c) => {
    onClose();
    c.run();
  };
  return (
    <Dialog className="finder" label="Find" onClose={onClose}>
      <input
        autoFocus aria-label="Find a screen, an action or a case" placeholder="Find a screen, an action or a case"
        value={query}
        onChange={(e) => { setQuery(e.target.value); setIndex(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            const step = e.key === "ArrowDown" ? 1 : -1;
            setIndex((i) => (i + step + found.length) % Math.max(1, found.length));
          }
          if (e.key === "Enter" && found[index]) run(found[index]);
        }}
      />
      <ul>
        {found.map((c, i) => (
          <li key={c.name}>
            <button type="button" className={i === index ? "on" : ""} onMouseEnter={() => setIndex(i)} onClick={() => run(c)}>
              {c.name}<small>{c.hint}</small>
            </button>
          </li>
        ))}
        {!found.length && <li className="empty">Nothing found.</li>}
      </ul>
    </Dialog>
  );
}

export default function App() {
  const [view, setView] = useState(readView);
  const [cases, setCases] = useState([]);
  const [offline, setOffline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState(null);
  const [drawer, setDrawer] = useState(null);
  const [scoring, setScoring] = useState(false);
  const [finding, setFinding] = useState(false);
  const [tour, setTour] = useState(-1);
  const [lab, setLab] = useState(START);
  const [labSource, setLabSource] = useState("");
  const [file, setFile] = useState(null); // a real payment or address
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState("");
  const [desk, setDesk] = useState("live");
  const live = useLive(view === "live");
  const replay = useReplay(view === "storm" && !drawer);

  const check = useCallback((query) => {
    setChecking(true);
    setCheckError("");
    checkLedger(query)
      .then((found) => {
        setFile(found);
        document.querySelector(".drawer")?.scrollTo(0, 0);
      })
      .catch((err) => setCheckError(errorText(err)))
      .finally(() => setChecking(false));
  }, []);

  const go = useCallback((name) => {
    window.location.hash = `/${name}`;
  }, []);

  useEffect(() => {
    const onHash = () => {
      setView(readView());
      setDrawer(null);
      setFile(null);
      setCheckError("");
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // On a phone the menu scrolls sideways: keep the current screen in sight.
  useEffect(() => {
    document.querySelector(".topbar [aria-current]")?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [view]);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setFinding(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadCases = useCallback(() => {
    setLoading(true);
    return getAlerts({ include_low: true, limit: 500 })
      .then((rows) => {
        setCases(rows);
        setOffline(false);
      })
      .catch(() => {
        setOffline(true);
      })
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    loadCases();
  }, [loadCases]);
  // The server may start after this page was opened: keep trying.
  const retryReplay = useRef(null);
  retryReplay.current = replay.error ? replay.retry : null;
  useEffect(() => {
    if (!offline) return undefined;
    const timer = setInterval(() => {
      loadCases();
      retryReplay.current?.();
    }, 4000);
    return () => clearInterval(timer);
  }, [offline, loadCases]);

  const openTerrain = useCallback((item) => {
    const show = (input) => {
      setLab(input);
      setLabSource(`${item.transaction_id || item.id}, ${money(item.amount)}`);
      setDrawer(null);
      go("terrain");
    };
    // A replayed payment carries all its inputs. For a saved case the server
    // rebuilds them, so the terrain shows the same score as the case file.
    if (!item.transaction_id) show(toLabInput(item));
    else getLabInput(item.transaction_id).then(show).catch(() => show(toLabInput(item)));
  }, [go]);

  const setTourStep = (step) => {
    if (step < 0 || step >= TOUR.length) {
      setTour(-1);
      return;
    }
    setTour(step);
    go(TOUR[step][0]);
  };

  const commands = useMemo(() => [
    ...Object.entries(VIEWS).map(([key, name]) => ({ name, hint: "Screen", run: () => go(key) })),
    { name: "Score a card payment", hint: "Action", run: () => { setDesk("cards"); go("cases"); setScoring(true); } },
    { name: "Restart the replay map", hint: "Action", run: () => { go("storm"); replay.restart(); } },
    { name: "Start the guided demo", hint: "Action", run: () => setTourStep(0) },
    ...cases.map((c) => ({
      name: c.transaction_id,
      hint: `${money(c.amount)}, ${c.risk_level}, ${c.account_id}`,
      run: () => { setDesk("cards"); setSelectedId(c.transaction_id); go("cases"); },
    })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [cases, go, replay.restart]);

  return (
    <div className={`app ${tour >= 0 ? "touring" : ""}`}>
      <header className="topbar">
        <a className="brand" href="#/live" aria-label="VajrAI, go to live payments">
          <img src="/vajra.svg" alt="" width="34" height="34" />
          <span>VajrAI</span>
          <span className="brand-hindi" lang="hi" title="Vajra: the thunderbolt">वज्र</span>
        </a>
        <nav aria-label="Screens">
          {Object.entries(MAIN).map(([key, name]) => (
            <a key={key} href={`#/${key}`} aria-current={view === key ? "page" : undefined}>{name}</a>
          ))}
          <select
            className={`simulations ${SIMULATIONS[view] ? "on" : ""}`} aria-label="Simulations"
            value={SIMULATIONS[view] ? view : ""} onChange={(e) => go(e.target.value)}
          >
            <option value="" disabled>Simulations</option>
            {Object.entries(SIMULATIONS).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select>
        </nav>
        <div className="row topbar-tools">
          <button type="button" className="btn ghost small" onClick={() => setFinding(true)}>Find <kbd>Ctrl K</kbd></button>
          <button type="button" className="btn bolt small" onClick={() => setTourStep(0)}>Guided demo</button>
        </div>
      </header>

      <main key={view}>
        {view === "live" && (
          <Live live={live} onOpen={setFile} onCheck={check} checking={checking} checkError={file ? "" : checkError} />
        )}
        {view === "cards" && <RealCards />}
        {view === "storm" && <Storm replay={replay} onOpen={setDrawer} onNavigate={go} />}
        {view === "cases" && (
          <Cases
            desk={desk} setDesk={setDesk} onCheck={check}
            cases={cases} offline={offline} loading={loading} selectedId={selectedId}
            onSelect={setSelectedId} onScore={() => setScoring(true)} onTerrain={openTerrain} onReload={loadCases}
            onReviewed={(id, label, note) => {
              setSelectedId(id);
              setCases((list) => list.map((c) =>
                (c.transaction_id === id ? { ...c, review_label: label, review_note: note } : c)));
            }}
          />
        )}
        {view === "terrain" && <Terrain input={lab} setInput={setLab} source={labSource} />}
        {view === "thief" && <Thief />}
        {view === "duel" && <Duel onOpen={setDrawer} />}
        {view === "proof" && <Proof info={replay.info} error={replay.error} retry={replay.retry} />}
      </main>

      {SIMULATIONS[view] && view !== "storm" && (
        <p className="simulated">A simulation: it uses Sparkov, a simulated card dataset.</p>
      )}

      {file && (
        <Dialog className="drawer" label="Payment file" onClose={() => setFile(null)}>
          {checking && <p className="drawer-note" role="status">Asking the public ledger…</p>}
          {checkError && <p className="drawer-note" role="alert">{checkError}</p>}
          {file.kind === "address"
            ? <AddressFile item={file} onCheck={check} onClose={() => setFile(null)} />
            : <LiveFile key={file.txid} item={file} onCheck={check} onClose={() => setFile(null)} />}
        </Dialog>
      )}
      {drawer && (
        <Dialog className="drawer" label="Case file" onClose={() => setDrawer(null)}>
          <CaseFile item={drawer} onTerrain={openTerrain} onClose={() => setDrawer(null)} />
        </Dialog>
      )}
      {scoring && (
        <Dialog className="modal" label="Score a payment" onClose={() => setScoring(false)}>
          <ScoreForm
            onClose={() => setScoring(false)}
            onScored={(result) => {
              setScoring(false);
              setSelectedId(result.transaction_id);
              loadCases();
            }}
          />
        </Dialog>
      )}
      {finding && <Finder commands={commands} onClose={() => setFinding(false)} />}

      {tour >= 0 && (
        <aside className="tour" aria-label="Guided demo">
          <p><b>{tour + 1} of {TOUR.length}, {VIEWS[TOUR[tour][0]]}</b>{TOUR[tour][1]}</p>
          <div className="row">
            <button type="button" className="btn ghost small" onClick={() => setTour(-1)}>End</button>
            {tour > 0 && <button type="button" className="btn ghost small" onClick={() => setTourStep(tour - 1)}>Back</button>}
            <button type="button" className="btn bolt small" onClick={() => setTourStep(tour + 1)}>
              {tour === TOUR.length - 1 ? "Finish" : "Next"}
            </button>
          </div>
        </aside>
      )}
    </div>
  );
}
