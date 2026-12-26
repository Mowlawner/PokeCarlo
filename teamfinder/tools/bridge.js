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
const { Battle, Dex, TeamValidator, Teams } = require(path.join(showdownDir, 'dist', 'sim'));

const STAT_IDS = ['hp', 'atk', 'def', 'spa', 'spd', 'spe'];
const MOVE_KEYS = [
	'num', 'name', 'type', 'category', 'basePower', 'accuracy', 'priority', 'target', 'pp',
	'flags', 'secondary', 'secondaries', 'self', 'boosts', 'drain', 'recoil', 'heal', 'multihit',
	'selfSwitch', 'volatileStatus', 'sideCondition', 'slotCondition', 'weather', 'terrain',
	'pseudoWeather', 'status', 'forceSwitch', 'critRatio', 'willCrit', 'ohko', 'stallingMove',
	'breaksProtect', 'isZ', 'isMax', 'overrideOffensiveStat', 'overrideDefensiveStat',
	'ignoreDefensive', 'ignoreEvasion', 'selfdestruct', 'mindBlownRecoil', 'struggleRecoil',
	'hasCrashDamage', 'damage', 'tracksTarget', 'smartTarget', 'spreadModifier',
	'overrideOffensivePokemon', 'overrideDefensivePokemon', 'hasSheerForce', 'ignoreAbility',
	'multiaccuracy', 'critModifier', 'ignoreNegativeOffensive', 'ignorePositiveDefensive',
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
			weightkg: s.weightkg, nfe: !!s.nfe, isMega: !!s.isMega, requiredItem: s.requiredItem || null,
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
		// names of special-case handlers, so the Python calc can tell what it must model
		out.callbacks = Object.keys(m).filter(k => typeof m[k] === 'function');
		if (m.condition) out.callbacks.push(...Object.keys(m.condition).filter(k => typeof m.condition[k] === 'function').map(k => `condition.${k}`));
		moves[m.id] = JSON.parse(JSON.stringify(out));
	}
	const abilities = {};
	for (const a of dex.abilities.all()) {
		if (a.isNonstandard) continue;
		abilities[a.id] = { id: a.id, name: a.name, banned: ruleTable.isBanned(`ability:${a.id}`) };
	}
	const natures = {};
	for (const n of dex.natures.all()) natures[n.id] = { name: n.name, plus: n.plus || null, minus: n.minus || null };
	// damageTaken codes: 0 neutral, 1 super effective, 2 resisted, 3 immune
	const types = {};
	for (const t of dex.types.all()) {
		if (t.isNonstandard) continue;
		types[t.name] = {};
		for (const [atk, code] of Object.entries(t.damageTaken)) if (dex.types.get(atk).exists) types[t.name][atk] = code;
	}

	return {
		format: {
			id: format.id, name: format.name, mod: format.mod, gameType: format.gameType,
			pickedTeamSize: ruleTable.pickedTeamSize, minTeamSize: ruleTable.minTeamSize,
			maxTeamSize: ruleTable.maxTeamSize, adjustLevel: ruleTable.adjustLevel,
			evLimit: ruleTable.evLimit, statPoints: dex.currentMod.startsWith('champions'),
			itemClause: ruleTable.has('itemclause') ? Number(ruleTable.valueRules.get('itemclause') || 1) : null,
			speciesClause: ruleTable.has('speciesclause'),
		},
		statIds: STAT_IDS, species, items, moves, abilities, natures, types,
	};
}

/**
 * Reference damage rolls from the simulator itself (used to validate the Python calc).
 *
 * req: {format, attacker, defender (PokemonSet JSON), move, mega_attacker, mega_defender,
 *       weather, terrain, atk_boosts, def_boosts, atk_status, def_status, atk_hp, def_hp
 *       (fractions), spread, crit, def_screens[], helping_hand, fainted_allies}
 * Battles are built in the real format, entry effects are then reset so the requested
 * state is exactly what applies. Returns all 16 rolls, or null if the move can't damage. With Parental Bond each roll
 * is the total of both hits (same random factor), as `calc.damage` reports it.
 */
const FILLER = {
	species: 'Snorlax', ability: 'Gluttony', item: '', moves: ['Protect'], nature: 'Serious',
	evs: { hp: 0, atk: 0, def: 0, spa: 0, spd: 0, spe: 0 }, level: 50,
};

function calc(req) {
	const battle = new Battle({ formatid: req.format, seed: [1, 2, 3, 4] });
	battle.setPlayer('p1', { name: 'A', team: [req.attacker, FILLER] });
	battle.setPlayer('p2', { name: 'B', team: [req.defender, FILLER] });
	if (battle.requestState === 'teampreview') {
		battle.choose('p1', 'team 12');
		battle.choose('p2', 'team 12');
	}
	const atk = battle.p1.active[0];
	const def = battle.p2.active[0];
	if (req.mega_attacker && atk.canMegaEvo) battle.actions.runMegaEvo(atk);
	if (req.mega_defender && def.canMegaEvo) battle.actions.runMegaEvo(def);

	// Reset what entry abilities did, then apply the requested state. Field effects go first
	// so anything they trigger (e.g. terrain seeds) is undone by the boost/volatile reset.
	battle.field.clearWeather();
	battle.field.clearTerrain();
	if (req.weather) battle.field.setWeather(req.weather, atk);
	if (req.terrain) battle.field.setTerrain(req.terrain, atk);
	for (const side of battle.sides) {
		for (const id of Object.keys(side.sideConditions)) side.removeSideCondition(id);
		for (const p of side.active) {
			if (!p) continue;
			p.clearBoosts();
			for (const v of Object.keys(p.volatiles)) if (v !== 'dynamax') p.removeVolatile(v);
		}
	}
	if (req.atk_boosts) Object.assign(atk.boosts, req.atk_boosts);
	if (req.def_boosts) Object.assign(def.boosts, req.def_boosts);
	for (const [p, st] of [[atk, req.atk_status], [def, req.def_status]]) {
		if (st) { p.status = st; p.statusState = { id: st, target: p }; }
	}
	if (req.atk_hp !== undefined) atk.hp = Math.max(1, Math.floor(atk.maxhp * req.atk_hp));
	if (req.def_hp !== undefined) def.hp = Math.max(1, Math.floor(def.maxhp * req.def_hp));
	for (const sc of req.def_screens || []) battle.p2.addSideCondition(sc, def);
	if (req.helping_hand) atk.addVolatile('helpinghand', battle.p1.active[1]);
	if (req.fainted_allies) battle.p1.totalFainted = req.fainted_allies;

	battle.activePokemon = atk;   // Mega Sol and similar check the moving Pokémon
	battle.activeTarget = def;    // Unaware checks the active target
	const hps = [atk.hp, def.hp];
	// items can be used up by a damage calc (resist berries); restore them before every roll
	const items = [[atk, atk.item], [def, def.item]];
	const tr = battle.trunc;
	const rolls = [];
	let finalType = null;
	let category = null;
	let parental = false;
	for (let r = 0; r < 16; r++) {
		battle.randomizer = d => tr(tr(d * (100 - r)) / 100);
		for (const [p, it] of items) {
			if (p.item !== it) { p.item = it; p.itemState = battle.initEffectState({ id: it, target: p }); }
		}
		atk.hp = hps[0];
		def.hp = hps[1];
		let move = battle.dex.getActiveMove(req.move);
		battle.activeMove = move;
		// priority as the action queue computes it (Gale Wings, Grassy Glide, Prankster, ...)
		move.priority = battle.runEvent('ModifyPriority', atk, null, move, move.priority);
		// the type/move modification steps useMove performs before damage
		battle.singleEvent('ModifyType', move, null, atk, def, move, move);
		battle.singleEvent('ModifyMove', move, null, atk, def, move, move);
		move = battle.runEvent('ModifyType', atk, def, move, move);
		move = battle.runEvent('ModifyMove', atk, def, move, move);
		battle.runEvent('TryPrimaryHit', def, atk, move);
		move.willCrit = !!req.crit || !!move.willCrit;
		move.spreadHit = !!req.spread;
		move.hit = 1;
		finalType = move.type;
		category = move.category;
		if (move.category === 'Status') break;
		// TryHit is where absorb/immunity abilities (Soundproof, Flash Fire, ...) and Psychic
		// Terrain's priority block live; getDamage alone skips them
		const ownTryHit = battle.singleEvent('TryHit', move, null, def, atk, move);
		if (!ownTryHit && ownTryHit !== 0) break;
		const tryHit = battle.runEvent('TryHit', def, atk, move);
		if (!tryHit && tryHit !== 0) break;
		const d = battle.actions.getDamage(atk, def, move, true);
		if (d === false || d === null || d === undefined || d < 0) break;
		// Parental Bond: the total of both hits with the same roll; hit 2 sees the target after hit 1 (HP lowered,
		// a resist berry eaten, Knock Off's item removed). Disguise and Focus Sash act in onDamage, outside getDamage.
		const pbAbility = battle.dex.abilities.get('parentalbond');
		if (atk.hasAbility('parentalbond')) pbAbility.onPrepareHit.call(battle, atk, def, move);
		if (move.multihitType === 'parentalbond') {
			parental = true;
			def.hp = Math.max(1, def.hp - d);
			if (move.id === 'knockoff' && d > 0) def.takeItem(atk);
			move.hit = 2;
			const d2 = battle.actions.getDamage(atk, def, move, true);
			rolls.push(d + (d2 > 0 ? d2 : 0));
			continue;
		}
		rolls.push(d);
	}
	return {
		rolls: rolls.length ? rolls : null, type: finalType, category, parental_bond: parental,
		// items as they were before the first roll (a roll may consume them)
		attacker: { species: atk.species.name, maxhp: atk.maxhp, stats: atk.storedStats, hp: hps[0],
			ability: atk.ability, item: items[0][1], types: atk.getTypes() },
		defender: { species: def.species.name, maxhp: def.maxhp, stats: def.storedStats, hp: hps[1],
			ability: def.ability, item: items[1][1], types: def.getTypes() },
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
		else if (req.cmd === 'calc') {
			result = (req.batch || [req]).map(r => {
				try { return calc(r); } catch (e) { return { error: String(e && e.stack || e).split('\n').slice(0, 3).join(' | ') }; }
			});
		}
		else if (req.cmd === 'version') result = version();
		else throw new Error(`unknown cmd ${req.cmd}`);
		resp = { id: req.id, ok: true, result };
	} catch (e) {
		resp = { id: req.id, ok: false, error: String(e && e.stack || e) };
	}
	process.stdout.write(JSON.stringify(resp) + '\n');
});
