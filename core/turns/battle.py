"""Controlador da batalha: rodadas, turno atual, acoes e condicao de vitoria/derrota.

A apresentacao so chama estes metodos; nenhuma regra fica na UI.
"""
from __future__ import annotations

import math
import random
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from core.characters import GameCatalog
from core.combat import (
    AttackOutcome, BattleUnit, ItemOutcome, SpellOutcome, resolve_attack, resolve_item, resolve_spell,
)
from core.terrain import BattleMap, MoveRange, Pos
from core.combat import experience
from core.turns import ai
from core.turns.turn_order import round_order

PLAYER_TEAM = "ally"
ONGOING, VICTORY, DEFEAT = "ongoing", "victory", "defeat"


class ObjectiveLike(Protocol):
    def status(self, units: Iterable[BattleUnit]) -> str: ...
    def describe(self) -> str: ...


@dataclass(frozen=True, slots=True)
class TurnStart:
    unit: BattleUnit
    round: int
    new_round: bool
    regen: int          # HP recuperado por terreno (vila) no inicio do turno
    hazard: int = 0     # HP perdido por terreno perigoso (lava, brejo) no inicio do turno
    aura: int = 0       # HP recuperado pela aura de um clerigo aliado proximo
    bleed: int = 0      # HP perdido por sangramento (necromante inimigo a ate 2 casas)
    buffs_ended: tuple = ()   # bonus de cancao que acabaram neste turno (atributos)
    poison: int = 0           # HP perdido por veneno (arma peconhenta) no inicio do turno
    gear_hp: int = 0          # HP recuperado pelo equipamento (regenera X%)
    gear_mp: int = 0          # MP recuperado pelo equipamento
    stunned: bool = False     # atordoado (Chuva e Carga): perde este turno
    puppet_end: bool = False  # marionete do Pacto dos Ossos desabou neste turno (ver Battle.events)
    cleansed: bool = False    # Cetal Ice da bardo: veneno e sangramento removidos neste turno


class Battle:
    def __init__(self, battle_map: BattleMap, units: list[BattleUnit], catalog: GameCatalog,
                 rng: random.Random, behaviors: dict[BattleUnit, str] | None = None,
                 objective: ObjectiveLike | None = None, drops: dict[BattleUnit, dict] | None = None,
                 xp_scale: float = 1.0):
        self.map = battle_map
        self.xp_scale = xp_scale           # encontros aleatorios do mapa-mundi rendem menos XP
        self.objective = objective
        self.units = units
        self.catalog = catalog
        self.rng = rng
        self.behaviors = behaviors or {}
        self.drops = drops or {}           # unidade -> {"gold": n, "drops": [{"material"|"item", "chance"}]}
        self.loot_gold = 0
        self.loot: list[dict] = []         # itens recolhidos (dicts de ItemRef), ja sorteados
        self.last_loot: list[str] = []     # nomes recolhidos na ultima acao (para a UI)
        self.last_gold = 0                 # ouro recolhido na ultima acao (para a UI)
        self.round = 0
        self.fallen: dict[BattleUnit, int] = {}     # unidade caida -> rodada em que caiu (ressurreicao)
        self.sync_used: set[str] = set()            # duplas que ja fizeram ataque sincrono nesta rodada
        self.ai_sync = True                         # a IA (inimigos; nas simulacoes, os dois lados) usa sincronos
        self._queue: list[BattleUnit] = []
        self.current: BattleUnit | None = None
        self.turn_origin: Pos | None = None
        self.events: list[tuple] = []
        # nivel e XP dos herois no inicio da batalha: base da XP da reserva (core/events/reserve.py)
        self.xp_start = {u.character.name: (u.character.level, u.character.xp) for u in units if u.team == "ally"}      # ("puppet_rise", unidade, turnos) / ("puppet_explode", unidade, atordoados)

    # ---------- consultas ----------
    def living(self) -> list[BattleUnit]:
        return [u for u in self.units if u.is_alive]

    # ---------- caidos e ressurreicao ----------
    def _track_fallen(self) -> None:
        from core.combat.puppet import explode, is_puppet
        for u in self.units:
            if not u.is_alive and is_puppet(u):          # marionete derrubada antes da hora: explode igual
                self.events.append(("puppet_explode", u, explode(u, self.units)))
            if not u.is_alive and u not in self.fallen:
                self.fallen[u] = self.round
                self._orphan_kill(u)
            if u.is_alive and u.kill_credited:           # voltou a vida: a proxima queda conta de novo
                u.kill_credited = False
                u.damage_by.clear()

    def _orphan_kill(self, unit: BattleUnit) -> None:
        """Queda sem golpe final (marionete que desaba, terreno): o bonus de abate vai para quem causou dano."""
        from core.combat import experience
        from core.combat.resolver import ActionOutcome, _award_xp
        if unit.kill_credited or not unit.damage_by:
            return
        with experience.scaled(self.xp_scale):
            outcome = ActionOutcome()
            outcome.xp = experience.kill_xp(unit)
            if not outcome.xp:
                return
            _award_xp(outcome, self.rng, ("ally",))
        self.events.append(("kill_xp", unit, outcome))

    def rounds_left(self, unit: BattleUnit) -> int:
        """Rodadas que restam para ressuscitar o caido (0 = perdido nesta batalha)."""
        from core.combat.revive import REVIVE_ROUNDS
        if unit.is_alive or unit not in self.fallen:
            return 0
        return max(0, REVIVE_ROUNDS - (self.round - self.fallen[unit]))

    def bodies(self, team: str | None = None) -> list[BattleUnit]:
        """Caidos ainda no mapa (dentro do prazo de ressurreicao)."""
        self._track_fallen()
        return [u for u in self.units if not u.is_alive and self.rounds_left(u) > 0
                and (team is None or u.team == team)]

    def revivable(self, caster: BattleUnit) -> list[BattleUnit]:
        """Aliados caidos que `caster` alcanca (casa livre de vivos, dentro do prazo e do alcance)."""
        from core.combat.revive import revive_range
        rng = revive_range(caster.character)
        occupied = {u.pos for u in self.living()}
        return [u for u in self.bodies(caster.team) if u.pos not in occupied
                and abs(u.pos[0] - caster.pos[0]) + abs(u.pos[1] - caster.pos[1]) <= rng]

    def _revive(self, spell_id: str, level: int, target_pos: Pos) -> SpellOutcome:
        from core.characters.spells import known_spells
        from core.combat import experience
        from core.combat.resolver import SpellEffect, _award_xp
        caster = self.current
        spell = self.catalog.get_spell(spell_id)
        lv = spell.level(level)
        if known_spells(caster.character, self.catalog).get(spell_id, 0) < level:
            raise ValueError(f"{caster.name} nao conhece {spell.name}")
        target = next((u for u in self.revivable(caster) if u.pos == tuple(target_pos)), None)
        if target is None:
            raise ValueError("Nenhum aliado caido ao alcance nesta casa")
        from core.combat.weapon_fx import mp_cost
        cost = mp_cost(caster, lv.mp, "revive")
        if not caster.character.spend_mp(cost):
            raise ValueError(f"{caster.name} nao tem MP suficiente")
        hp = max(1, round(target.character.stats.max_hp * lv.power / 100))
        target.character.hp = hp
        self.fallen.pop(target, None)
        outcome = SpellOutcome(spell_name=spell.name, spell_id=spell_id, style=spell.style, spell_level=level,
                               kind="revive", mp_spent=cost)
        outcome.effects.append(SpellEffect(target, hp, hp, False))
        outcome.xp = {caster: experience.revive_xp(hp, target.character.stats.max_hp)}
        _award_xp(outcome, self.rng, ("ally",))
        return outcome

    def status(self) -> str:
        if self.objective is not None:
            return self.objective.status(self.units)
        teams = {u.team for u in self.living()}
        if PLAYER_TEAM not in teams:
            return DEFEAT
        if teams == {PLAYER_TEAM}:
            return VICTORY
        return ONGOING

    @property
    def is_player_turn(self) -> bool:
        from core.combat.puppet import is_puppet
        return self.current is not None and self.current.team == PLAYER_TEAM and not is_puppet(self.current)

    def upcoming(self, n: int = 8) -> list[BattleUnit]:
        """Proximas unidades a agir (resto da rodada atual)."""
        return [u for u in self._queue if u.is_alive][:n]

    def move_range(self, unit: BattleUnit | None = None) -> MoveRange:
        return ai.move_range_for(unit or self.current, self.map, self.living())

    # ---------- fluxo de turnos ----------
    def start(self) -> TurnStart:
        from core.combat.skill_points import start as start_sp
        for u in self.units:
            start_sp(u)
        return self._advance()

    def end_turn(self) -> TurnStart | None:
        """Encerra o turno atual; retorna o proximo, ou None se a batalha acabou."""
        self.current = None
        if self.status() != ONGOING:
            return None
        return self._advance()

    def resume(self) -> TurnStart:
        """Retoma o turno atual (apos carregar um save), sem regenerar de novo."""
        return TurnStart(self.current, self.round, False, 0)

    def loot_state(self) -> dict[str, Any]:
        return {"gold": self.loot_gold, "items": list(self.loot)}

    def restore_loot_state(self, data: dict[str, Any]) -> None:
        self.loot_gold = data.get("gold", 0)
        self.loot = list(data.get("items", []))

    def turn_state(self) -> dict[str, Any]:
        index = {u: i for i, u in enumerate(self.units)}
        return {
            "round": self.round,
            "queue": [index[u] for u in self._queue],
            "current": index[self.current] if self.current else None,
            "turn_origin": list(self.turn_origin) if self.turn_origin else None,
            "fallen": {str(index[u]): r for u, r in self.fallen.items()},
            "buffs": {str(index[u]): [dict(b) for b in u.buffs] for u in self.units if u.buffs},
            "sp": {str(index[u]): u.sp for u in self.units if u.sp},
            "damage_by": {str(index[u]): {str(index[a]): d for a, d in u.damage_by.items() if a in index}
                          for u in self.units if u.damage_by},
            "kill_credited": [index[u] for u in self.units if u.kill_credited],
            "sync_used": sorted(self.sync_used),
            "xp_start": {k: list(v) for k, v in self.xp_start.items()},
        }

    def restore_turn_state(self, data: dict[str, Any]) -> None:
        self.round = data["round"]
        self._queue = [self.units[i] for i in data["queue"]]
        self.current = self.units[data["current"]] if data["current"] is not None else None
        self.turn_origin = tuple(data["turn_origin"]) if data["turn_origin"] else None
        self.fallen = {self.units[int(i)]: r for i, r in data.get("fallen", {}).items()}
        self.sync_used = set(data.get("sync_used", []))
        if "xp_start" in data:
            self.xp_start = {k: tuple(v) for k, v in data["xp_start"].items()}
        for i, bl in data.get("buffs", {}).items():
            self.units[int(i)].buffs = [dict(b) for b in bl]
        for u in self.units:
            u.sp = 0
        for i, sp in data.get("sp", {}).items():
            self.units[int(i)].sp = sp
        for u in self.units:
            u.damage_by, u.kill_credited = {}, False
        for i, led in data.get("damage_by", {}).items():
            self.units[int(i)].damage_by = {self.units[int(a)]: d for a, d in led.items()}
        for i in data.get("kill_credited", []):
            self.units[int(i)].kill_credited = True

    def _advance(self) -> TurnStart:
        new_round = False
        self._queue = [u for u in self._queue if u.is_alive]
        if not self._queue:
            self.round += 1
            self._queue = round_order(self.units, self.rng)
            new_round = True
            self.sync_used = set()
        self._track_fallen()
        self.current = self._queue.pop(0)
        self.turn_origin = self.current.pos
        from core.combat.puppet import explode, puppet_buff
        pb = puppet_buff(self.current)
        if pb is not None:
            if pb["pct"] <= 0:              # acabou o tempo: desaba e explode, sem agir
                self.events.append(("puppet_explode", self.current, explode(self.current, self.units)))
                self._track_fallen()
                return TurnStart(self.current, self.round, new_round, 0, puppet_end=True)
            pb["pct"] -= 1
        regen = self._apply_terrain_regen(self.current)
        hazard = self._apply_terrain_hazard(self.current)
        cleansed = self._chant_cleanse(self.current)
        aura = self._apply_heal_aura(self.current)
        from core.combat.buffs import buff_pct, tick
        stunned = bool(buff_pct(self.current, "stun"))
        if stunned:                     # pct = turnos que ainda perde (sincronos: 1; Corte Relampago: 2)
            for b in self.current.buffs:
                if b["stat"] == "stun":
                    b["pct"] -= 1
            self.current.buffs[:] = [b for b in self.current.buffs if not (b["stat"] == "stun" and b["pct"] <= 0)]
        venom = min(buff_pct(self.current, "poison"), self.current.character.hp - 1)
        venom = self.current.character.take_damage(venom) if venom > 0 else 0
        cut = min(buff_pct(self.current, "bleed"), self.current.character.hp - 1)   # Flecha Sangrenta
        cut = self.current.character.take_damage(cut) if cut > 0 else 0
        ended = tuple(tick(self.current))
        gear_hp, gear_mp = self._apply_gear_regen(self.current)
        ts = TurnStart(self.current, self.round, new_round, regen, hazard, aura, self._apply_bleed(self.current) + cut, ended,
                       venom, gear_hp, gear_mp, stunned, cleansed=cleansed)
        self._track_fallen()
        return ts

    def _apply_gear_regen(self, unit: BattleUnit) -> tuple[int, int]:
        """Equipamento que regenera HP (% do maximo) e MP no inicio do turno."""
        import math
        from core.combat.weapon_fx import fx
        ch = unit.character
        hp_pct, mp = fx(unit, "hp_regen"), int(fx(unit, "mp_regen"))
        hp = ch.heal(math.ceil(ch.stats.max_hp * hp_pct / 100)) if hp_pct and ch.hp < ch.stats.max_hp else 0
        got_mp = 0
        if mp and ch.stats.max_mp:
            before = ch.mp
            ch.mp = min(ch.stats.max_mp, ch.mp + mp)
            got_mp = ch.mp - before
        return hp, got_mp

    def _apply_bleed(self, unit: BattleUnit) -> int:
        """Necromantes (bleed_aura) fazem inimigos a ate N casas sangrar no inicio do turno deles.
        Vale o maior sangramento; nunca derruba (deixa ao menos 1 HP)."""
        best = 0
        for u in self.units:
            aura = u.character.char_class.bleed_aura
            if aura and u.is_alive and u.is_enemy_of(unit):
                radius, hp = aura
                if abs(u.pos[0] - unit.pos[0]) + abs(u.pos[1] - unit.pos[1]) <= radius:
                    best = max(best, hp)
        from core.combat.weapon_fx import immune
        if immune(unit):
            return 0
        dmg = min(best, unit.character.hp - 1)
        return unit.character.take_damage(dmg) if dmg > 0 else 0

    CHANT_RADIUS = 2

    def _chanters(self, unit: BattleUnit) -> list:
        """Bardos aliados (ou a propria) com o Cetal Ice ativo a ate CHANT_RADIUS casas."""
        from core.combat.buffs import buff_pct
        return [u for u in self.units if u.is_alive and u.team == unit.team and buff_pct(u, "chant")
                and abs(u.pos[0] - unit.pos[0]) + abs(u.pos[1] - unit.pos[1]) <= self.CHANT_RADIUS]

    def _chant_cleanse(self, unit: BattleUnit) -> bool:
        """Cetal Ice: tira veneno e sangramento antes de fazerem efeito neste turno."""
        if not self._chanters(unit):
            return False
        bad = [b for b in unit.buffs if b["stat"] in ("poison", "bleed")]
        unit.buffs[:] = [b for b in unit.buffs if b not in bad]
        return bool(bad)

    def _apply_heal_aura(self, unit: BattleUnit) -> int:
        """Clerigos (heal_aura) curam aliados a ate N casas no inicio do turno deles; vale a maior aura.
        Com o Cetal Ice ativo, a aura da bardo cura X% do HP maximo (inclusive a propria bardo)."""
        best = 0
        from core.combat.buffs import buff_pct
        for u in self._chanters(unit):
            best = max(best, math.ceil(unit.character.stats.max_hp * buff_pct(u, "chant") / 100))
        for u in self.units:
            aura = u.character.char_class.heal_aura
            if aura and u is not unit and u.is_alive and u.team == unit.team:
                from core.combat.weapon_fx import fx
                radius, hp = aura[0], aura[1] + int(fx(u, "heal_aura"))
                if abs(u.pos[0] - unit.pos[0]) + abs(u.pos[1] - unit.pos[1]) <= radius:
                    best = max(best, hp)
        return unit.character.heal(best) if best else 0

    def _apply_terrain_hazard(self, unit: BattleUnit) -> int:
        from core.combat.affinity import hazard_damage
        dmg = hazard_damage(unit, self.map)
        return unit.character.take_damage(dmg) if dmg else 0

    def _apply_terrain_regen(self, unit: BattleUnit) -> int:
        from core.combat.affinity import regen_pct
        pct = regen_pct(unit, self.map)
        if not pct:
            return 0
        return unit.character.heal(math.ceil(unit.character.stats.max_hp * pct / 100))

    # ---------- acoes da unidade atual ----------
    def move_current(self, dest: Pos) -> list[Pos]:
        reach = self.move_range()
        if not reach.can_reach(dest):
            raise ValueError(f"{self.current.name} nao alcanca {dest}")
        self.current.pos = dest
        return reach.path_to(dest)

    def undo_move(self) -> None:
        self.current.pos = self.turn_origin

    def attack(self, target: BattleUnit) -> AttackOutcome:
        with experience.scaled(self.xp_scale):
            return self._attack(target)

    def _attack(self, target: BattleUnit) -> AttackOutcome:
        outcome = resolve_attack(self.current, target, self.map, self.living(), self.rng)
        self._harvest()
        self._track_fallen()
        return outcome

    def cast(self, spell_id: str, level: int, target_pos: Pos) -> SpellOutcome:
        caster = self.current
        with experience.scaled(self.xp_scale):
            outcome = self._cast(spell_id, level, target_pos)
        spell = self.catalog.get_spell(spell_id)
        if spell.puppet:                    # Pacto dos Ossos: quem morreu se ergue como marionete
            from core.combat.puppet import raise_puppet
            from dataclasses import replace
            for i, e in enumerate(outcome.effects):
                if e.killed and raise_puppet(e.target, caster, spell.puppet):
                    self.fallen.pop(e.target, None)
                    self.behaviors[e.target] = ai.AGGRESSIVE
                    outcome.effects[i] = replace(e, puppet=spell.puppet)
                    self.events.append(("puppet_rise", e.target, spell.puppet))
        return outcome

    def _cast(self, spell_id: str, level: int, target_pos: Pos) -> SpellOutcome:
        if self.catalog.get_spell(spell_id).kind == "revive":
            return self._revive(spell_id, level, target_pos)
        outcome = resolve_spell(self.current, spell_id, level, target_pos, self.map, self.living(),
                                self.catalog, self.rng)
        self._harvest()
        return outcome

    def _harvest(self) -> None:
        """Recolhe ouro e sorteia drops dos inimigos que acabaram de cair."""
        self._track_fallen()
        self.last_loot = []
        self.last_gold = 0
        for u in [u for u in self.drops if not u.is_alive]:
            table = self.drops.pop(u)
            self.loot_gold += table.get("gold", 0)
            self.last_gold += table.get("gold", 0)
            for d in table.get("drops", []):
                if self.rng.uniform(0, 100) >= d.get("chance", 100):
                    continue
                ref = {"kind": "material", "id": d["material"]} if "material" in d else dict(d["item"])
                self.loot.append(ref)
                self.last_loot.append(_loot_name(ref, self.catalog))

    # ---------- ataques sincronos ----------
    def sync_options(self):
        """[(parceiro, combo)] para o heroi da vez (core/combat/sync.py)."""
        from core.combat.sync import options
        if self.current is None:
            return []
        return options(self.current, self.living(), self.upcoming(), self.sync_used, self.catalog, self.map)

    def sync_targets(self, partner: BattleUnit) -> list[BattleUnit]:
        from core.combat.sync import targets_for
        return targets_for(self.current, partner, self.living(), self.catalog, self.map)

    def sync_attack(self, partner: BattleUnit, target: BattleUnit):
        """Ataque sincrono: o parceiro gasta o turno dele (sai da fila da rodada)."""
        with experience.scaled(self.xp_scale):
            return self._sync_attack(partner, target)

    def _sync_attack(self, partner: BattleUnit, target: BattleUnit):
        from core.combat.resolver import _award_xp
        from core.combat.sync import pair_key, resolve_sync
        if partner not in [p for p, _ in self.sync_options()]:
            raise ValueError("Esse parceiro nao pode fazer ataque sincrono agora")
        if target not in self.sync_targets(partner):          # alvo fora do alcance dos dois: recusa
            raise ValueError("Alvo fora do alcance da dupla")
        outcome = resolve_sync(self.current, partner, target, self.map, self.living(), self.catalog, self.rng)
        self.sync_used.add(pair_key(self.current, partner))
        if self.current.team == "enemy":
            from core.combat.sync import ENEMY_KEY
            self.sync_used.add(ENEMY_KEY)
        self._queue = [u for u in self._queue if u is not partner]
        _award_xp(outcome, self.rng, ("ally",))
        self._harvest()
        self._track_fallen()
        return outcome

    def item_bodies(self, user: BattleUnit) -> list[BattleUnit]:
        """Aliados caidos colados em `user` (casa livre), para a Pena da Fenix."""
        occupied = {u.pos for u in self.living()}
        return [u for u in self.bodies(user.team) if u.pos not in occupied
                and abs(u.pos[0] - user.pos[0]) + abs(u.pos[1] - user.pos[1]) <= 1]

    def use_item(self, slot: int, target: BattleUnit) -> ItemOutcome:
        with experience.scaled(self.xp_scale):
            return self._use_item(slot, target)

    def _use_item(self, slot: int, target: BattleUnit) -> ItemOutcome:
        item = self.catalog.get_consumable(self.current.character.items[slot])
        if item.kind == "revive":
            if target not in self.item_bodies(self.current):
                raise ValueError("Nenhum aliado caido ao lado nesta casa")
            self.current.character.remove_item(slot)
            hp = max(1, round(target.character.stats.max_hp * item.power / 100))
            target.character.hp = hp
            self.fallen.pop(target, None)
            return ItemOutcome(item_name=item.name, kind="revive", target=target, amount=hp)
        return resolve_item(self.current, slot, target, self.catalog, self.rng)

    # ---------- IA ----------
    def plan_ai_turn(self) -> ai.AIPlan:
        behavior = self.behaviors.get(self.current, ai.AGGRESSIVE)
        return ai.plan_turn(self.current, self.map, self.living(), self.catalog, behavior)

    def execute_ai_action(self, plan: ai.AIPlan):
        """Aplica o plano: move a unidade e resolve a acao. A UI anima `plan.path` antes.
        Depois de andar, a IA troca a acao por um ataque sincrono quando ha dupla disponivel (sync.ai_choice);
        devolve entao um SyncOutcome. Curas planejadas nunca sao trocadas."""
        self.current.pos = plan.destination
        healing = plan.action == "spell" and self.catalog.get_spell(plan.spell[0]).kind != "damage"
        if not healing and self.ai_sync:
            from core.combat.sync import ai_choice
            pick = ai_choice(self.current, self.living(), self.upcoming(), self.sync_used, self.map, self.catalog, self.rng)
            if pick:
                return self.sync_attack(*pick)
        if plan.action == "attack" and plan.target and plan.target.is_alive:
            return self.attack(plan.target)
        if plan.action == "spell":
            spell_id, lv = plan.spell
            return self.cast(spell_id, lv, plan.spell_target)
        return None


def _loot_name(ref: dict, catalog: GameCatalog) -> str:
    kind = ref["kind"]
    if kind == "material":
        return catalog.get_material(ref["id"]).name
    if kind == "weapon":
        return catalog.get_weapon(ref["id"], ref.get("upgrade", 0)).display_name
    if kind == "accessory":
        return catalog.get_accessory(ref["id"]).name
    return catalog.get_consumable(ref["id"]).name
