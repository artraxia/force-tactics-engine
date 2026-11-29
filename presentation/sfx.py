"""Efeitos sonoros (assets/sfx/<nome>_<k>.ogg, gerados por tools/sfx16.py).

Uso nas cenas: `from presentation.sfx import SFX; SFX.play("hit")`. Sem mixer ou sem arquivos, nao faz nada.
Cada nome tem variacoes (_0, _1, _2) sorteadas sem repetir a anterior. N liga/desliga (no Game).
"""
from __future__ import annotations

import random
from pathlib import Path

import pygame

VOLUME = {"song": 0.55, "bard_dance": 0.55, "healing_chant": 0.55, "cursor": 0.18, "confirm": 0.3, "cancel": 0.3, "step": 0.22, "coin": 0.5, "alert": 0.45,
          "hesitate": 0.5, "level_up": 0.6}
DEFAULT_VOLUME = 0.7

WEAPON_SWING = {"sword": "swing_blade", "dagger": "swing_blade", "axe": "swing_heavy", "lance": "swing_pierce",
                "spear": "swing_pierce", "bow": "swing_bow", "crossbow": "swing_bow", "staff": "swing_staff",
                "rod": "swing_staff", "natural": "swing_claw", "fist": "swing_fist",
                "greatsword": "swing_heavy", "maul": "swing_heavy"}
CLASS_WEAPON_ORDER = ("natural", "fist", "sword", "lance", "spear", "axe", "bow", "crossbow", "staff", "rod", "dagger",
                     "greatsword", "maul")
SPELL_SOUND = {"song": "song", "bard_dance": "bard_dance", "cetal_ice": "healing_chant", "holy": "heal", "protect": "heal", "blaze": "fire", "freeze": "ice", "bolt": "bolt", "drain": "drain", "thorns": "drain", "miasma": "drain", "sandstorm": "bolt", "dragon_fire": "fire", "heal": "heal", "aura": "heal",
               "seiken": "seiken_hit", "mawashi_geri": "kick_hit", "kiai": "ki_blast", "ibuki": "heal",
               "smoke_bomb": "smoke", "backstab": "crit", "swift_slash": "crit", "focused_shot": "hit",
               "water_jet": "ice", "water_shield": "heal", "double_strike": "hit", "charge": "crit", "death_dive": "crit",
               "precise_shot": "hit", "north_fury": "crit", "full_focus": "cast", "berserk": "cast"}
STYLE_SWING = {"strike": "swing_fist", "ki": "kiai"}
TECH_SWING = {"mawashi_geri": "swing_kick"}          # som do preparo por tecnica (senao, o do estilo)


class Sfx:
    def __init__(self) -> None:
        self.enabled = True
        self.sounds: dict[str, list[pygame.mixer.Sound]] = {}
        self._last: dict[str, int] = {}

    def setup(self, folder: Path, enabled: bool = True) -> None:
        self.enabled = enabled
        self.sounds = {}
        if not pygame.mixer.get_init():
            return
        pygame.mixer.set_num_channels(16)
        for path in sorted(Path(folder).glob("*.ogg")):
            name = path.stem.rsplit("_", 1)[0]
            try:
                snd = pygame.mixer.Sound(str(path))
            except pygame.error:
                continue
            snd.set_volume(VOLUME.get(name, DEFAULT_VOLUME))
            self.sounds.setdefault(name, []).append(snd)

    def play(self, name: str | None) -> None:
        if not (self.enabled and name and name in self.sounds):
            return
        options = self.sounds[name]
        k = random.randrange(len(options))
        if len(options) > 1 and k == self._last.get(name):
            k = (k + 1) % len(options)
        self._last[name] = k
        options[k].play()

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled


SFX = Sfx()


def swing_for(unit) -> str:
    """Som do golpe pela arma equipada (ou pela primeira arma da classe: monstros usam 'natural')."""
    ch = unit.character
    types = ch.char_class.weapon_types
    kind = ch.weapon.type if ch.weapon else next((t for t in CLASS_WEAPON_ORDER if t in types), "natural")
    return WEAPON_SWING.get(kind, "swing_blade")


def is_block(damage: int, max_hp: int) -> bool:
    """Golpe que acertou mas quase nao feriu: conta como defendido (som de escudo)."""
    return damage <= max(1, round(max_hp * 0.10))
