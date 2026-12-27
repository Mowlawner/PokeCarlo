// Doubles parity, step 2 (node): replay dbl_parity_gen.py's games in the pinned Showdown with the same teams, Gen 5 PRNG seed and choices.
// usage: node dbl_parity_sd.js IN.json OUT.json   (env SD_DIST = path of vendor/pokemon-showdown/dist)
const fs = require('fs');
const {Battle} = require(process.env.SD_DIST + '/sim/battle');
const {Teams} = require(process.env.SD_DIST + '/sim/teams');
const games = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = [];
for (const g of games) {
  const res = {error: null, winner: null, turns: null, log: [], rejected: 0, left_over: 0};
  try {
    const teams = g.teams.map(t => Teams.pack(Teams.import(t)));
    const b = new Battle({formatid: 'gen9championsvgc2026regmd', seed: g.seed, p1: {name: 'p1', team: teams[0]}, p2: {name: 'p2', team: teams[1]}});
    let i = 0;
    for (; i < g.choices.length; i++) {
      const [side, ch] = g.choices[i];
      const ok = b.choose(side, ch);
      if (!ok) { res.rejected++; res.error = `choice ${i} rejected: ${side} ${ch}`; break; }
    }
    res.left_over = g.choices.length - i;
    res.winner = b.winner || null; res.turns = b.turn; res.ended = b.ended; res.log = b.log.slice();
  } catch (e) { res.error = String(e && e.stack || e).slice(0, 400); }
  out.push(res);
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
console.log(out.length, 'games replayed;', out.filter(r => r.error).length, 'with an error');
