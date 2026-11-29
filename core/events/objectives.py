"""Condicoes de vitoria e derrota de cada batalha."""
from __future__ import annotations

from core.i18n import tr

from collections.abc import Iterable
from dataclasses import dataclass

from core.combat import BattleUnit
from core.turns.battle import DEFEAT, ONGOING, PLAYER_TEAM, VICTORY

DEFEAT_ALL = "defeat_all"
DEFEAT_BOSS = "defeat_boss"


@dataclass(frozen=True, slots=True)
class Objective:
    type: str = DEFEAT_ALL
    boss: str | None = None      # nome da unidade chefe (DEFEAT_BOSS)
    leader: str | None = None    # se este aliado cair, a batalha esta perdida (como o heroi no SF2)

    @classmethod
    def from_dict(cls, data: dict | None) -> Objective:
        data = data or {}
        obj = cls(type=data.get("type", DEFEAT_ALL), boss=data.get("boss"), leader=data.get("leader"))
        if obj.type not in (DEFEAT_ALL, DEFEAT_BOSS):
            raise ValueError(f"Objetivo desconhecido: {obj.type!r}")
        if obj.type == DEFEAT_BOSS and not obj.boss:
            raise ValueError("Objetivo defeat_boss precisa do campo 'boss'")
        return obj

    def describe(self) -> str:
        goal = tr('Derrotar {boss}', boss=tr(self.boss)) if self.type == DEFEAT_BOSS else tr('Derrotar todos os inimigos')
        if self.leader:
            goal += tr('  (proteja {leader})', leader=self.leader)
        return goal

    def status(self, units: Iterable[BattleUnit]) -> str:
        units = list(units)
        alive = [u for u in units if u.is_alive]
        from core.combat.puppet import is_puppet
        allies = [u for u in alive if u.team == PLAYER_TEAM and not is_puppet(u)]   # marionete nao segura a batalha
        if not allies:
            return DEFEAT
        if self.leader and any(u.name == self.leader and u.team == PLAYER_TEAM and not u.is_alive
                               for u in units):
            return DEFEAT
        if self.type == DEFEAT_BOSS:
            if any(u.name in (self.boss, tr(self.boss)) and u.team != PLAYER_TEAM and not u.is_alive for u in units):
                return VICTORY
        if all(u.team == PLAYER_TEAM for u in alive):
            return VICTORY
        return ONGOING
