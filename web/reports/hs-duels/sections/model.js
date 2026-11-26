// Theoretical Duels run: ends at 12 wins or 3 losses; constant, independent win probability p.
// Same dynamic programme as src/hs_duels/metrics.py:run_model (equality is checked in the UI tests).
export const MAX_WINS = 12, MAX_LOSSES = 3;

export function runModel(p) {
  const q = 1 - p;
  let state = new Map([['0,0', 1]]);
  const dist = new Array(MAX_WINS + 1).fill(0);
  const reachFight = [];
  let eLosses = 0;
  for (let step = 0; step < MAX_WINS + MAX_LOSSES - 1; step++) {
    let total = 0;
    for (const v of state.values()) total += v;
    reachFight.push(total);
    const next = new Map();
    for (const [key, pr] of state) {
      const [w, l] = key.split(',').map(Number);
      for (const [w2, l2, pp] of [[w + 1, l, pr * p], [w, l + 1, pr * q]]) {
        if (w2 === MAX_WINS || l2 === MAX_LOSSES) { dist[w2] += pp; eLosses += l2 * pp; }
        else next.set(`${w2},${l2}`, (next.get(`${w2},${l2}`) || 0) + pp);
      }
    }
    state = next;
    if (!state.size) break;
  }
  const eWins = dist.reduce((a, v, k) => a + k * v, 0);
  const reachWins = dist.map((_, k) => dist.slice(k).reduce((a, v) => a + v, 0));
  return { p, dist, expectedWins: eWins, expectedLosses: eLosses, expectedFights: eWins + eLosses, p12: dist[MAX_WINS], reachWins, reachFight };
}

/** Expected value of a per-final-wins quantity (array of 13 means, null = no data) under the model. */
export function expectedBy(p, perWins) {
  const m = runModel(p);
  let s = 0, covered = 0;
  m.dist.forEach((pr, k) => { if (perWins[k] != null) { s += pr * perWins[k]; covered += pr; } });
  return { value: covered > 0.999999 ? s : null, covered };
}
