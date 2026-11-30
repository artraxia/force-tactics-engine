"""Campanha: sequencia de batalhas, grupo de herois persistente e montagem de cada batalha.

Arquivos:
  data/campaign.json            {"name", "first_battle"}
  data/battles/<id>.json        mapa, objetivo, quem entra no grupo, posicoes iniciais, inimigos, proxima batalha
"""
from __future__ import annotations

from core.i18n import tr

import json
import random
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from core.characters import Character, GameCatalog, create_character
from core.combat import BattleUnit
from core.events.objectives import Objective
from core.terrain import BattleMap, Pos, TerrainRegistry, load_battle_map
from core.town import Inventory, ItemRef
from core.turns import AGGRESSIVE, Battle


@dataclass(frozen=True)
class BattleDefinition:
    id: str
    name: str
    map_path: Path
    objective: Objective
    joins: list[dict]              # personagens que entram no grupo nesta batalha
    start_positions: list[Pos]     # posicoes do grupo, na ordem do grupo
    enemies: list[dict]
    next: str | None = None
    intro: str = ""
    reward_gold: int = 0
    town: dict | None = None       # cidade visitada ANTES desta batalha (nome, estoques)
    encounter: bool = False        # encontro aleatorio do mapa-mundi (pode fugir; nao avanca a campanha)
    scale_as: str | None = None    # encontro: fase da campanha usada para o Novo Jogo+


def load_battle_definition(data_dir: str | Path, battle_id: str) -> BattleDefinition:
    data_dir = Path(data_dir)
    raw = json.loads((data_dir / "battles" / f"{battle_id}.json").read_text(encoding="utf-8"))
    return definition_from_raw(raw, data_dir)


def definition_from_raw(raw: dict, data_dir: str | Path) -> BattleDefinition:
    data_dir = Path(data_dir)
    return BattleDefinition(
        id=raw["id"],
        name=tr(raw["name"]),
        map_path=(data_dir.parent / raw["map"]).resolve(),
        objective=Objective.from_dict(raw.get("objective")),
        joins=raw.get("joins", []),
        start_positions=[tuple(p) for p in raw["start_positions"]],
        enemies=raw["enemies"],
        next=raw.get("next"),
        intro=tr(raw.get("intro", "")) if raw.get("intro") else "",
        reward_gold=raw.get("reward_gold", 0),
        town=_translate_town(raw.get("town")),
        encounter=raw.get("encounter", False),
        scale_as=raw.get("scale_as"),
    )


@dataclass
class CampaignState:
    battle_id: str | None                      # None = campanha concluida
    party: list[Character] = field(default_factory=list)
    completed: list[str] = field(default_factory=list)
    inventory: Inventory = field(default_factory=Inventory)
    reserve: list[Character] = field(default_factory=list)   # herois disponiveis que nao estao no grupo
    leader: str = ""
    enemy_rolls: dict[str, list[dict]] = field(default_factory=dict)   # fase -> inimigos sorteados (variacao)
    cycle: int = 0                             # Novo Jogo+: 0 = primeira campanha, 1 = NG+1...
    world_pos: dict | None = None              # mapa-mundi: {"world": nome do capitulo, "pos": [x, y]}
    safe_pos: dict | None = None               # ultima cidade/parada segura (para onde o grupo recua)
    chests: list[str] = field(default_factory=list)   # baus ja abertos (ids)
    encounter: dict | None = None              # encontro aleatorio em andamento (definicao crua)

    @property
    def finished(self) -> bool:
        return self.battle_id is None

    def to_dict(self) -> dict[str, Any]:
        return {"battle_id": self.battle_id, "completed": list(self.completed),
                "party": [c.to_dict() for c in self.party], "inventory": self.inventory.to_dict(),
                "reserve": [c.to_dict() for c in self.reserve], "leader": self.leader,
                "enemy_rolls": self.enemy_rolls, "cycle": self.cycle, "world_pos": self.world_pos,
                "safe_pos": self.safe_pos, "chests": list(self.chests), "encounter": self.encounter}

    @classmethod
    def from_dict(cls, data: dict[str, Any], catalog: GameCatalog) -> CampaignState:
        return cls(battle_id=data["battle_id"], completed=list(data.get("completed", [])),
                   party=[Character.from_dict(c, catalog) for c in data.get("party", [])],
                   inventory=Inventory.from_dict(data.get("inventory")),
                   reserve=[Character.from_dict(c, catalog) for c in data.get("reserve", [])],
                   leader=data.get("leader", ""), enemy_rolls=dict(data.get("enemy_rolls", {})),
                   cycle=data.get("cycle", 0), world_pos=data.get("world_pos"), safe_pos=data.get("safe_pos"),
                   chests=list(data.get("chests", [])), encounter=data.get("encounter"))

    @property
    def everyone(self) -> list[Character]:
        return self.party + self.reserve

    def suggested_party(self, size: int) -> list[str]:
        """Sugestao de formacao: o lider + os primeiros do elenco (ordem do roster), ate `size`."""
        names = [c.name for c in self.everyone]
        names.sort(key=lambda n: n != self.leader)
        return names[:size]

    def set_party(self, names: list[str]) -> None:
        """Define quem entra em batalha (ordem dada; o lider sempre em primeiro)."""
        chosen = {n for n in names} | ({self.leader} if self.leader else set())
        all_chars = self.everyone
        party = [c for c in all_chars if c.name in chosen]
        party.sort(key=lambda c: (c.name != self.leader, names.index(c.name) if c.name in names else 999))
        self.party = party
        self.reserve = [c for c in all_chars if c.name not in chosen]


def new_campaign(data_dir: str | Path, catalog: GameCatalog | None = None,
                 rng: random.Random | None = None) -> CampaignState:
    """Campanha nova. Com `catalog`, cria todo o elenco de data/roster.json na reserva (grupo vazio ate a selecao)."""
    data_dir = Path(data_dir)
    raw = json.loads((data_dir / "campaign.json").read_text(encoding="utf-8"))
    state = CampaignState(battle_id=raw["first_battle"], inventory=Inventory(gold=raw.get("start_gold", 0)))
    roster_file = data_dir / "roster.json"
    if catalog is not None and roster_file.exists():
        roster = json.loads(roster_file.read_text(encoding="utf-8"))
        state.reserve = [_spawn_hero(h, catalog) for h in roster["heroes"]]
        state.leader = roster.get("leader", state.reserve[0].name if state.reserve else "")
    return state


def rename_heroes(state: CampaignState, data_dir: str | Path) -> list[tuple[str, str]]:
    """Saves antigos: herois renomeados no roster ("renamed": {antigo: novo}) mudam de nome (e o lider)."""
    roster_file = Path(data_dir) / "roster.json"
    if not roster_file.exists():
        return []
    renamed = json.loads(roster_file.read_text(encoding="utf-8")).get("renamed", {})
    done = []
    names = {c.name for c in state.everyone}
    for ch in state.everyone:
        new = renamed.get(ch.name)
        if new and new not in names:
            done.append((ch.name, new))
            ch.name = new
    for old, new in done:
        if state.leader == old:
            state.leader = new
    return done


def add_new_heroes(state: CampaignState, data_dir: str | Path, catalog: GameCatalog,
                   rng: random.Random | None = None) -> list[str]:
    """Saves antigos: herois que entraram no roster depois vao para a reserva. Devolve os nomes adicionados."""
    roster_file = Path(data_dir) / "roster.json"
    if not roster_file.exists():
        return []
    names = {c.name for c in state.everyone}
    added = []
    for h in json.loads(roster_file.read_text(encoding="utf-8"))["heroes"]:
        if h["name"] not in names:
            state.reserve.append(_spawn_hero(h, catalog))
            added.append(h["name"])
    return added


def _spawn_hero(entry: dict, catalog: GameCatalog) -> Character:
    """Herois nao variam: cada um nasce sempre com os mesmos status (semente fixa pelo nome),
    em todo Novo jogo. Depois, so o save guarda a evolucao dele."""
    return _spawn(entry, catalog, random.Random(f"heroi:{entry['name']}"))


def _translate_town(town: dict | None) -> dict | None:
    if not town:
        return town
    return {**town, **{k: tr(town[k]) for k in ("name", "greeting") if town.get(k)}}


def _spawn(entry: dict, catalog: GameCatalog, rng: random.Random) -> Character:
    ch = create_character(catalog, tr(entry["name"]), entry["class"], entry.get("level", 1), rng,
                          weapon=entry.get("weapon"), accessory=entry.get("accessory"),
                          items=entry.get("items"), equipment=entry.get("equipment"),
                          upgrade=entry.get("upgrade", 0))
    if entry.get("offhand"):                 # 2a arma (ex.: bardo com arco curto + adaga)
        ch.equip_offhand(catalog.get_weapon(entry["offhand"]))
    return ch


def setup_battle(defn: BattleDefinition, state: CampaignState, catalog: GameCatalog,
                 registry: TerrainRegistry, rng: random.Random) -> Battle:
    """Adiciona quem entra no grupo, posiciona o grupo e os inimigos e cria o `Battle`."""
    names = {c.name for c in state.everyone}
    for entry in defn.joins:
        if entry["name"] not in names:
            state.party.append(_spawn_hero(entry, catalog))
            names.add(entry["name"])

    if not state.party:
        raise ValueError("Grupo vazio: escolha a formacao antes da batalha")
    battle_map: BattleMap = load_battle_map(defn.map_path, registry)
    units: list[BattleUnit] = []
    behaviors: dict[BattleUnit, str] = {}
    drops: dict[BattleUnit, dict] = {}
    for ch, pos in zip(state.party, defn.start_positions):   # grupo maior que as posicoes fica de fora
        units.append(BattleUnit(ch, pos, "ally"))
    entries = state.enemy_rolls.get(defn.id, defn.enemies)       # versao sorteada, se houver
    if state.cycle:                                               # Novo Jogo+: escala pelo nivel do grupo
        from core.events.ngplus import apply_ng_traits, party_power, scale_enemies
        fighters = [ch for ch, _ in zip(state.party, defn.start_positions)]
        entries = scale_enemies(entries, defn.scale_as or defn.id, state.cycle, party_power(fighters), catalog)
    boost = enemy_stat_pct(defn.map_path.parent.parent / "data")
    for entry in entries:
        ch = _spawn(entry, catalog, rng)
        if state.cycle:
            apply_ng_traits(ch, entry, catalog)
        if boost:
            reinforce(ch, boost)
        u = BattleUnit(ch, tuple(entry["pos"]), "enemy")
        units.append(u)
        behaviors[u] = entry.get("ai", AGGRESSIVE)
        if entry.get("gold") or entry.get("drops"):
            drops[u] = {"gold": entry.get("gold", 0), "drops": entry.get("drops", [])}
    return Battle(battle_map, units, catalog, rng, behaviors, objective=battle_objective(defn, state), drops=drops,
                  xp_scale=encounter_xp_scale(defn, state))


@lru_cache(maxsize=4)
def _campaign_raw(data_dir: str) -> dict:
    return json.loads((Path(data_dir) / "campaign.json").read_text(encoding="utf-8"))


def enemy_stat_pct(data_dir: str | Path) -> int:
    """Dificuldade geral: % extra em todos os atributos e no HP dos inimigos (data/campaign.json).
    FT_ENEMY_PCT=<n> no ambiente substitui o valor (simulacoes comparativas)."""
    import os
    if os.environ.get("FT_ENEMY_PCT"):
        return int(os.environ["FT_ENEMY_PCT"])
    try:
        return int(_campaign_raw(str(data_dir)).get("enemy_stat_pct", 0))
    except OSError:
        return 0


def reinforce(ch: Character, pct: int) -> None:
    for a, v in ch.attributes.items():
        ch.attributes[a] = round(v * (100 + pct) / 100)
    ch.hp_base = round(ch.hp_base * (100 + pct) / 100)
    ch.full_restore()


def encounter_xp_scale(defn: BattleDefinition, state: CampaignState) -> float:
    if not defn.encounter:
        return 1.0
    from core.events.encounter import xp_scale_for
    fighters = [ch for ch, _ in zip(state.party, defn.start_positions)]
    return xp_scale_for(fighters, defn.scale_as or state.battle_id, state.cycle)


def prepare_enemies(state: CampaignState, defn: BattleDefinition, data_dir: str | Path, catalog: GameCatalog,
                    rng: random.Random, enabled: bool) -> bool:
    """Inimigos variaveis: sorteia a fase uma vez (fica no save ate a vitoria). Desligado, volta a fase original.

    Devolve True se a fase esta usando uma versao sorteada.
    """
    if defn.encounter:
        return False
    if not enabled:
        state.enemy_rolls.pop(defn.id, None)
        return False
    if defn.id not in state.enemy_rolls:
        from core.events.variation import raw_battle, roll_enemies
        state.enemy_rolls[defn.id] = roll_enemies(raw_battle(data_dir, defn.id), data_dir, catalog, rng)
    return True


def battle_objective(defn: BattleDefinition, state: CampaignState) -> Objective:
    """O lider a proteger e sempre o lider atual do grupo (pode ser trocado na Formacao)."""
    obj = defn.objective
    if obj.leader and state.leader and any(c.name == state.leader for c in state.party):
        return replace(obj, leader=state.leader)
    return obj


def complete_battle(state: CampaignState, defn: BattleDefinition, battle: Battle | None = None) -> list[str]:
    """Vitoria: herois restaurados (como na igreja do SF2), recompensas recolhidas e campanha avanca.

    Devolve as linhas do relatorio de recompensas (ouro e itens).
    """
    for ch in state.party:
        ch.full_restore()
    if battle is not None:                     # quem ficou de fora tambem evolui (core/events/reserve.py)
        from core.events.reserve import train_reserve
        train_reserve(state.everyone, battle)
    inv = state.inventory
    lines: list[str] = []
    from core.events.ngplus import GOLD_PER_CYCLE
    gold = round(defn.reward_gold * (1 + GOLD_PER_CYCLE * state.cycle)) + (battle.loot_gold if battle else 0)
    if gold:
        inv.gold += gold
        lines.append(tr('+{gold} ouro', gold=gold))
    for raw in (battle.loot if battle else []):
        ref = ItemRef.from_dict(raw)
        if inv.add(ref):
            lines.append(ref.name(battle.catalog))
    if defn.encounter:                         # encontro aleatorio: so recompensas, a campanha nao anda
        state.encounter = None
        return lines
    state.completed.append(defn.id)
    state.enemy_rolls.pop(defn.id, None)
    state.battle_id = defn.next
    return lines


def leave_encounter(state: CampaignState) -> None:
    """Fuga ou derrota num encontro: o grupo se recompoe (como na igreja) e o encontro some."""
    for ch in state.party:
        ch.full_restore()
    state.encounter = None
