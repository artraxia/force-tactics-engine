"""Unidade posicionada no campo de batalha (personagem + posicao + time)."""
from __future__ import annotations

from dataclasses import dataclass, field

from core.characters import Character
from core.terrain import MovementType, Pos


@dataclass(eq=False)  # identidade por objeto: pode ser chave de dict
class BattleUnit:
    character: Character
    pos: Pos
    team: str  # "ally" | "enemy"
    buffs: list = field(default_factory=list)   # bonus temporarios (core/combat/buffs.py)
    sp: int = 0          # pontos de tecnica (core/combat/skill_points.py): comecam zerados a cada batalha
    damage_by: dict = field(default_factory=dict)   # dano recebido por atacante (divisao do bonus de abate)
    kill_credited: bool = False                     # o bonus de abate desta queda ja foi distribuido

    @property
    def name(self) -> str:
        return self.character.name

    @property
    def move_points(self) -> int:
        from core.combat.weapon_fx import fx
        from core.combat.buffs import buff_mov
        return self.character.stats.mov + int(fx(self, "mov")) + buff_mov(self)

    @property
    def movement(self) -> MovementType:
        return self.character.movement

    @property
    def is_alive(self) -> bool:
        return self.character.is_alive

    def is_enemy_of(self, other: BattleUnit) -> bool:
        return self.team != other.team
