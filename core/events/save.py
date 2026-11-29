"""Save/load em JSON.

- Campanha (`save_campaign`): grupo + progresso. Gravado ao iniciar o jogo e a cada vitoria.
- Batalha em andamento (`save_battle`): campanha + todas as unidades, posicoes, HP/MP, rodada,
  fila de turnos e estado do sorteio. So pode ser feito no inicio do turno de um aliado.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from core.characters import Character, GameCatalog
from core.combat import BattleUnit
from core.events.campaign import BattleDefinition, CampaignState, battle_objective, encounter_xp_scale
from core.terrain import TerrainRegistry, load_battle_map
from core.turns import AGGRESSIVE, Battle

SAVE_VERSION = 1


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)   # escrita atomica: nunca deixa um save pela metade


def _read(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("version") != SAVE_VERSION:
        raise ValueError(f"Versao de save incompativel: {data.get('version')}")
    return data


def _rng_state(rng: random.Random) -> list:
    version, internal, gauss = rng.getstate()
    return [version, list(internal), gauss]


def _set_rng_state(rng: random.Random, state: list) -> None:
    rng.setstate((state[0], tuple(state[1]), state[2]))


# ---------- campanha ----------
def save_campaign(path: str | Path, state: CampaignState) -> None:
    _write(Path(path), {"version": SAVE_VERSION, "campaign": state.to_dict()})


def load_campaign(path: str | Path, catalog: GameCatalog) -> CampaignState:
    return CampaignState.from_dict(_read(Path(path))["campaign"], catalog)


# ---------- batalha em andamento ----------
def save_battle(path: str | Path, state: CampaignState, battle: Battle) -> None:
    if not battle.is_player_turn:
        raise ValueError("So e possivel salvar no turno de um aliado")
    party_index = {id(ch): i for i, ch in enumerate(state.party)}
    units = []
    for u in battle.units:
        entry: dict[str, Any] = {"pos": list(u.pos), "team": u.team,
                                 "ai": battle.behaviors.get(u, AGGRESSIVE)}
        if u in battle.drops:
            entry["drops"] = battle.drops[u]
        if id(u.character) in party_index:
            entry["party_index"] = party_index[id(u.character)]
        else:
            entry["character"] = u.character.to_dict()
        units.append(entry)
    _write(Path(path), {
        "version": SAVE_VERSION,
        "campaign": state.to_dict(),
        "battle": {"units": units, "turn": battle.turn_state(), "rng": _rng_state(battle.rng),
                   "loot": battle.loot_state()},
    })


def load_battle(path: str | Path, defn_loader, catalog: GameCatalog,
                registry: TerrainRegistry) -> tuple[CampaignState, BattleDefinition, Battle]:
    """`defn_loader(battle_id) -> BattleDefinition` (ex.: partial de load_battle_definition)."""
    data = _read(Path(path))
    state = CampaignState.from_dict(data["campaign"], catalog)
    if state.encounter:                      # encontro aleatorio do mapa-mundi
        from core.events.campaign import definition_from_raw
        defn = definition_from_raw(state.encounter, Path(__file__).resolve().parents[2] / "data")
    else:
        defn = defn_loader(state.battle_id)
    raw = data["battle"]
    units, behaviors, drops = [], {}, {}
    for e in raw["units"]:
        ch = state.party[e["party_index"]] if "party_index" in e else Character.from_dict(e["character"], catalog)
        u = BattleUnit(ch, tuple(e["pos"]), e["team"])
        units.append(u)
        behaviors[u] = e.get("ai", AGGRESSIVE)
        if "drops" in e:
            drops[u] = e["drops"]
    rng = random.Random()
    _set_rng_state(rng, raw["rng"])
    battle = Battle(load_battle_map(defn.map_path, registry), units, catalog, rng, behaviors,
                    objective=battle_objective(defn, state), drops=drops, xp_scale=encounter_xp_scale(defn, state))
    battle.restore_turn_state(raw["turn"])
    battle.restore_loot_state(raw.get("loot", {}))
    return state, defn, battle
