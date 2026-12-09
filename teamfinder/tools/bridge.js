#!/usr/bin/env node
/**
 * JSON-lines bridge to the Pokémon Showdown simulator's data and validator.
 *
 * Usage: node bridge.js <showdown_dir>
 * Each stdin line is a request {"id": .., "cmd": .., ...}; each stdout line is
 * {"id": .., "ok": true, "result": ..} or {"id": .., "ok": false, "error": ".."}.
 *
 * Commands:
 *   dex      {format}           -> species/items/moves/natures/format info for that format
 *   validate {format, teams[]}  -> one list of problems per team (export text in, [] = legal)
 *   version  {}                 -> showdown git revision if available
 */
'use strict';
const path = require('path');
const fs = require('fs');
const readline = require('readline');

const showdownDir = path.resolve(process.argv[2] || path.join(__dirname, '..', '..', 'vendor', 'pokemon-showdown'));
const { Dex, TeamValidator, Teams } = require(path.join(showdownDir, 'dist', 'sim'));

const STAT_IDS = ['hp', 'atk', 'def', 'spa', 'spd', 'spe'];
const MOVE_KEYS = [
	'num', 'name', 'type', 'category', 'basePower', 'accuracy', 'priority', 'target', 'pp',
	'flags', 'secondary', 'secondaries', 'self', 'boosts', 'drain', 'recoil', 'heal', 'multihit',
	'selfSwitch', 'volatileStatus', 'sideCondition', 'slotCondition', 'weather', 'terrain',
	'pseudoWeather', 'status', 'forceSwitch', 'critRatio', 'willCrit', 'ohko', 'stallingMove',
	'breaksProtect', 'isZ', 'isMax', 'overrideOffensiveStat', 'overrideDefensiveStat',
	'ignoreDefensive', 'ignoreEvasion', 'selfdestruct', 'mindBlownRecoil', 'struggleRecoil',
	'hasCrashDamage', 'damage', 'tracksTarget', 'smartTarget', 'spreadModifier',
];

function dumpDex(formatId) {
	const format = Dex.formats.get(formatId, true);
	if (!format.exists) throw new Error(`Unknown format ${formatId}`);
	const ruleTable = Dex.formats.getRuleTable(format);
	const validator = TeamValidator.get(format.id);
	const dex = validator.dex;

	const species = {};
	for (const s of dex.species.all()) {
		if (s.isNonstandard && !s.battleOnly) continue;
		if (s.battleOnly && dex.species.get(Array.isArray(s.battleOnly) ? s.battleOnly[0] : s.battleOnly).isNonstandard) continue;
		const outOfBattle = s.battleOnly ? dex.species.get(Array.isArray(s.battleOnly) ? s.battleOnly[0] : s.battleOnly) : s;
		const learnable = [];
		for (const m of dex.moves.all()) {
			if (m.isNonstandard || m.isZ || m.isMax) continue;
			const set = { species: outOfBattle.name, moves: [m.name] };
			// checkCanLearn mutates the sources object, so each check gets a fresh one
			if (!validator.checkCanLearn(m, outOfBattle, validator.allSources(outOfBattle), set)) learnable.push(m.id);
		}
		species[s.id] = {
			id: s.id, name: s.name, num: s.num, baseSpecies: s.baseSpecies, forme: s.forme,
			types: s.types, baseStats: s.baseStats, abilities: Object.values(s.abilities),
			weightkg: s.weightkg, isMega: !!s.isMega, requiredItem: s.requiredItem || null,
			battleOnly: s.battleOnly || null, outOfBattle: outOfBattle.name,
			tags: s.tags, isNonstandard: s.isNonstandard || null,
			banned: !!ruleTable.isBannedSpecies(s) || !!(s.battleOnly && ruleTable.isBannedSpecies(outOfBattle)),
			learnset: learnable,
		};
	}
	const items = {};
	for (const i of dex.items.all()) {
		if (i.isNonstandard) continue;
		items[i.id] = {
			id: i.id, name: i.name, megaStone: i.megaStone || null, isChoice: !!i.isChoice,
			isBerry: !!i.isBerry, banned: ruleTable.isBanned(`item:${i.id}`),
		};
	}
	const moves = {};
	for (const m of dex.moves.all()) {
		if (m.isNonstandard || m.isZ || m.isMax) continue;
		const out = { id: m.id };
		for (const k of MOVE_KEYS) if (m[k] !== undefined) out[k] = m[k];
		out.banned = ruleTable.isBanned(`move:${m.id}`);
		moves[m.id] = JSON.parse(JSON.stringify(out));
	}
	const abilities = {};
	for (const a of dex.abilities.all()) {
		if (a.isNonstandard) continue;
		abilities[a.id] = { id: a.id, name: a.name, banned: ruleTable.isBanned(`ability:${a.id}`) };
	}
	const natures = {};
	for (const n of dex.natures.all()) natures[n.id] = { name: n.name, plus: n.plus || null, minus: n.minus || null };

	return {
		format: {
			id: format.id, name: format.name, mod: format.mod, gameType: format.gameType,
			pickedTeamSize: ruleTable.pickedTeamSize, minTeamSize: ruleTable.minTeamSize,
			maxTeamSize: ruleTable.maxTeamSize, adjustLevel: ruleTable.adjustLevel,
			evLimit: ruleTable.evLimit, statPoints: dex.currentMod.startsWith('champions'),
			itemClause: ruleTable.has('itemclause') ? Number(ruleTable.valueRules.get('itemclause') || 1) : null,
			speciesClause: ruleTable.has('speciesclause'),
		},
		statIds: STAT_IDS, species, items, moves, abilities, natures,
	};
}

function validate(formatId, teams) {
	const validator = TeamValidator.get(formatId);
	return teams.map(text => {
		const team = Teams.import(text);
		if (!team) return ['Could not parse team'];
		return validator.validateTeam(team) || [];
	});
}

function version() {
	try {
		const head = fs.readFileSync(path.join(showdownDir, '.git', 'HEAD'), 'utf8').trim();
		if (head.startsWith('ref: ')) return fs.readFileSync(path.join(showdownDir, '.git', head.slice(5)), 'utf8').trim();
		return head;
	} catch { return 'unknown'; }
}

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', line => {
	if (!line.trim()) return;
	let req;
	try { req = JSON.parse(line); } catch (e) {
		process.stdout.write(JSON.stringify({ id: null, ok: false, error: `bad json: ${e.message}` }) + '\n');
		return;
	}
	let resp;
	try {
		let result;
		if (req.cmd === 'dex') result = dumpDex(req.format);
		else if (req.cmd === 'validate') result = validate(req.format, req.teams);
		else if (req.cmd === 'version') result = version();
		else throw new Error(`unknown cmd ${req.cmd}`);
		resp = { id: req.id, ok: true, result };
	} catch (e) {
		resp = { id: req.id, ok: false, error: String(e && e.stack || e) };
	}
	process.stdout.write(JSON.stringify(resp) + '\n');
});
