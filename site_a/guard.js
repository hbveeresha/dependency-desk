// Page-level protections around the unchanged pinned runtime.
export function guardFetch(origin, turn) {
  const nativeFetch = globalThis.fetch.bind(globalThis);
  globalThis.fetch = (input, init = {}) => {
    const url = new URL(input instanceof Request ? input.url : input, origin);
    const left = turn.deadline ? Math.max(0, turn.deadline - Date.now()) : 30000;
    const signals = [AbortSignal.timeout(left), init.signal].filter(Boolean);
    return nativeFetch(input, { ...init, signal: AbortSignal.any(signals),
      ...(url.origin === origin ? {} : { redirect: "error" }) });
  };
}
export function guardEngine(engine, turn, warn, ms = 480000) {
      const run = engine.runTurn.bind(engine);
  engine.runTurn = async (...args) => {
    turn.deadline = Date.now() + ms;  // cancels requests already in flight
    try { return await run(...args); } finally { turn.deadline = 0; }
  };
  engine.trace.addEventListener("event", ({ detail }) => {
    if (detail.kind?.startsWith("composition_")) warn(`Blocked: ${detail.target} (${detail.reason})`);
  });
}
