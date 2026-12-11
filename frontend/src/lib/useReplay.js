import { useCallback, useEffect, useRef, useState } from "react";
import { errorText, getReplayInfo, getReplayStream } from "../api/client";
import { isHeld } from "./format";

export const SPEEDS = { Slow: 1.5, Normal: 4, Fast: 14 }; // payments per second
const EMPTY = {
  seen: 0, held: 0, heldUsd: 0, missed: 0, missedUsd: 0, falseAlarms: 0, notable: [], clock: null,
};

export function outcomeOf(t) {
  const held = isHeld(t.risk_level);
  if (t.is_fraud) return held ? "held" : "missed";
  return held ? "false" : "genuine";
}

// Plays the test payments in order. The API scores them in small batches as
// they are needed; every subscriber is called once for each payment.
export default function useReplay(active) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState("Normal");
  const [tally, setTally] = useState(EMPTY);
  const buffer = useRef([]);
  const offset = useRef(0);
  const loading = useRef(false);
  const run = useRef(0);
  const listeners = useRef(new Set());

  const loadInfo = useCallback(() => {
    setError("");
    getReplayInfo().then(setInfo).catch((e) => setError(errorText(e)));
  }, []);
  useEffect(loadInfo, [loadInfo]);

  const size = info?.stream_size || 0;
  const done = size > 0 && tally.seen >= size;

  const fill = useCallback(() => {
    if (loading.current || offset.current >= size) return;
    loading.current = true;
    const thisRun = run.current;
    getReplayStream(offset.current)
      .then((rows) => {
        if (thisRun !== run.current) return;
        buffer.current.push(...rows);
        offset.current += rows.length;
      })
      .catch((e) => {
        if (thisRun === run.current) setError(errorText(e));
      })
      .finally(() => {
        if (thisRun === run.current) loading.current = false;
      });
  }, [size]);

  useEffect(() => {
    if (!active || !playing || !size || done || error) return undefined;
    fill();
    const timer = setInterval(() => {
      if (buffer.current.length < 25) fill();
      const t = buffer.current.shift();
      if (!t) return;
      const outcome = outcomeOf(t);
      listeners.current.forEach((fn) => fn(t, outcome));
      setTally((p) => ({
        seen: p.seen + 1,
        held: p.held + (outcome === "held" ? 1 : 0),
        heldUsd: p.heldUsd + (outcome === "held" ? t.amount : 0),
        missed: p.missed + (outcome === "missed" ? 1 : 0),
        missedUsd: p.missedUsd + (outcome === "missed" ? t.amount : 0),
        falseAlarms: p.falseAlarms + (outcome === "false" ? 1 : 0),
        notable: outcome === "genuine" ? p.notable : [{ ...t, outcome }, ...p.notable].slice(0, 12),
        clock: t.timestamp,
      }));
    }, 1000 / SPEEDS[speed]);
    return () => clearInterval(timer);
  }, [active, playing, size, done, error, speed, fill]);

  const restart = useCallback(() => {
    run.current += 1;
    buffer.current = [];
    offset.current = 0;
    loading.current = false;
    setTally(EMPTY);
    setError("");
    setPlaying(true);
    listeners.current.forEach((fn) => fn(null, "reset"));
  }, []);

  const subscribe = useCallback((fn) => {
    listeners.current.add(fn);
    return () => listeners.current.delete(fn);
  }, []);

  const retry = useCallback(() => {
    setError("");
    if (!size) loadInfo();
  }, [size, loadInfo]);

  return {
    info, error, playing, setPlaying, speed, setSpeed, tally, done, restart, subscribe, retry,
  };
}
