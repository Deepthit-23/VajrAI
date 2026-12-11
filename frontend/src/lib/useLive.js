import { useCallback, useEffect, useRef, useState } from "react";
import { errorText, getLive, setLiveSource } from "../api/client";

const KEEP = 900;

// Asks the server once a second for payments it has seen since the last answer.
export default function useLive(active) {
  const [state, setState] = useState(null);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const after = useRef(0);
  const started = useRef(0);
  const clockGap = useRef(0); // server time minus browser time, in seconds

  useEffect(() => {
    if (!active) return undefined;
    let stop = false;
    let timer;
    const tick = () => {
      if (document.hidden) {
        timer = setTimeout(tick, 1000);
        return;
      }
      getLive(after.current)
        .then((res) => {
          if (stop) return;
          const { items: fresh, ...rest } = res;
          clockGap.current = rest.now - Date.now() / 1000;
          // The server restarted or changed source: what we have is out of date.
          const renewed = started.current !== rest.started;
          started.current = rest.started;
          if (renewed && after.current > rest.seq) after.current = 0;
          else after.current = rest.seq;
          setItems((old) => (renewed ? fresh : fresh.length ? [...old, ...fresh].slice(-KEEP) : old));
          setState(rest);
          setError("");
        })
        .catch((err) => !stop && setError(errorText(err)))
        .finally(() => {
          if (!stop) timer = setTimeout(tick, 1000);
        });
    };
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [active]);

  const setSource = useCallback((source) => {
    setLiveSource(source).then(() => setItems([])).catch((err) => setError(errorText(err)));
  }, []);

  return { state, items, error, clockGap, setSource };
}
