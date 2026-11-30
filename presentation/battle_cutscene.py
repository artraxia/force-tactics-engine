"""Tela de batalha lateral estilo SF2: aliado a direita, inimigo a esquerda.

So reproduz um resultado ja calculado pelo core (AttackOutcome/SpellOutcome); nao decide nada.
Z/X/Enter pula a animacao.
"""
from __future__ import annotations

import math
import random

from core.i18n import tr

from dataclasses import dataclass

import pygame

from presentation.text import Font

from core.combat import AttackOutcome, BattleUnit, SpellOutcome
from core.combat.targeting import distance
from core.terrain import BattleMap
from presentation import ranged, vfx
from presentation.hud import COLORS
from presentation.sfx import SFX, SPELL_SOUND, STYLE_SWING, TECH_SWING, is_block, swing_for
from presentation.sprites import (
    POSE_BREATH, POSE_CROUCH, POSE_DEFEATED, POSE_FOLLOW, POSE_HURT, POSE_IDLE, POSE_RUN, POSE_SPECIAL, POSE_STRIKE,
    POSE_WINDUP, TECH_GUARD, TECH_POSES, SpriteBank,
)

INTRO = 0.35
LUNGE = 0.25
IMPACT = 0.45
BEAT_PAUSE = 0.35
OUTRO = 0.7
SCALE = 4
STRIKE_HOLD = 0.18     # quanto tempo a pose de golpe fica na tela apos o impacto
SHAKE = 5              # amplitude (px) do tremor de quem recebe dano
DASH = 0.42            # corte de velocidade entre um alvo e o proximo (tecnicas e magias de area)

GROUND = {
    "plain": ((96, 168, 80), (70, 138, 58)),
    "forest": ((60, 120, 52), (35, 85, 40)),
    "mountain": ((140, 126, 112), (110, 96, 84)),
    "shallow_water": ((80, 150, 210), (150, 200, 240)),
    "deep_water": ((34, 70, 150), (70, 110, 190)),
    "road": ((196, 170, 120), (170, 146, 100)),
    "village": ((150, 175, 110), (196, 170, 120)),
    # biomas
    "forest_floor": ((63, 107, 53), (40, 70, 36)), "dense_forest": ((34, 70, 36), (20, 45, 24)),
    "sand": ((227, 201, 138), (201, 168, 106)), "dune": ((214, 186, 120), (190, 160, 100)),
    "ruins": ((168, 134, 90), (130, 100, 70)), "quicksand": ((190, 160, 100), (150, 120, 80)), "palm_grove": ((190, 180, 110), (90, 140, 70)),
    "mud": ((107, 90, 62), (80, 66, 44)), "swamp_water": ((79, 122, 90), (47, 74, 60)), "dead_forest": ((90, 80, 62), (60, 52, 40)),
    "mound": ((120, 100, 70), (90, 110, 60)), "bog": ((40, 36, 30), (60, 52, 40)),
    "ash": ((90, 80, 72), (60, 54, 48)), "scorched_forest": ((70, 60, 56), (40, 34, 32)),
    "volcanic_rock": ((46, 42, 42), (80, 70, 66)), "lava": ((255, 106, 26), (196, 58, 10)),
}


@dataclass
class Beat:
    actor_side: str        # "left" | "right"
    kind: str              # "hit" | "crit" | "miss" | "spell"
    amount: int
    hp_after: int          # HP do alvo depois do golpe
    label: str
    swing: str | None = None    # som do preparo (arma / magia)
    impact: str | None = None   # som do impacto (hit, crit, miss, block ou elemento da magia)
    killed: bool = False
    alert: bool = False         # contra-ataque / ataque duplo
    vfx: str | None = None      # efeito de magia sobre o alvo (presentation/vfx.py)
    projectile: str | None = None   # ataque a distancia: camera segue o projetil (presentation/ranged.py)
    dist: int = 0
    tech: str | None = None         # tecnica marcial (poses proprias na folha de tecnicas do monge)
    target: object = None           # quem recebe o golpe (None = quem esta do outro lado); "dash" = o proximo alvo
    follow: bool = False            # magia de area: o efeito cai no proximo alvo sem conjurar de novo

    @property
    def length(self) -> float:
        if self.kind == "dash":
            return DASH
        return ranged.shot_length(self.dist) if self.projectile else LUNGE + IMPACT + BEAT_PAUSE

    @property
    def hit_at(self) -> float:
        """Instante (desde o inicio do golpe) em que o golpe/projetil acerta."""
        return ranged.hit_time(self.dist) if self.projectile else LUNGE


class BattleCutscene:
    def __init__(self, screen_size, hud, sprites: SpriteBank, battle_map: BattleMap,
                 left: BattleUnit, right: BattleUnit, beats: list[Beat], hp_start: dict[str, int],
                 title: str, spell_color=None):
        self.w, self.h = screen_size
        self.ambush_side = None
        self.hud = hud
        self.sprites = sprites
        self.map = battle_map
        self.units = {"left": left, "right": right}      # quem esta em cada lado no inicio
        self.beats = beats
        for b in beats:
            if b.target is None:
                b.target = self.units[_other(b.actor_side)]
        # HP por unidade (com varios alvos, o lado do alvo troca de lutador); hp_shown = o que cada lado mostra
        self._hp = {(self.units[k] if k in ("left", "right") else k): float(v) for k, v in hp_start.items()}
        self._hp_from = dict(self._hp)
        self.hp_shown = {side: self._hp.get(self.units[side], 0.0) for side in ("left", "right")}
        self.title = title
        self.spell_color = spell_color or (255, 150, 50)
        self.t = 0.0
        self.done = False
        self._rects: dict[str, pygame.Rect] = {}
        self.big = Font(44)
        self.starts: list[float] = []                   # inicio de cada golpe (a distancia dura mais)
        t = INTRO
        for b in beats:
            self.starts.append(t)
            t += b.length
        self._shots: dict[int, ranged.RangedShot] = {}
        self.sounds: list[tuple[float, str]] = []      # (instante, efeito) sincronizados com as poses
        for start, b in zip(self.starts, beats):
            if b.alert:
                self.sounds.append((max(0.01, start - 0.2), "alert"))
            if b.swing:
                swing_at = ranged.LAUNCH - 0.06 if b.projectile else max(0.0, LUNGE - 0.16)
                self.sounds.append((start + swing_at, b.swing))
            if b.impact:
                self.sounds.append((start + b.hit_at, b.impact))
            if b.killed:
                self.sounds.append((start + b.hit_at + 0.3, "kill"))

    # ---------- construcao a partir dos resultados do core ----------
    @classmethod
    def from_attack(cls, screen_size, hud, sprites, battle_map, outcome: AttackOutcome,
                    attacker: BattleUnit, defender: BattleUnit) -> BattleCutscene | None:
        if outcome.hesitated or not outcome.strikes:
            return None
        left, right = (defender, attacker) if attacker.team == "ally" else (attacker, defender)
        side = {left: "left", right: "right"}
        hp = {u: u.character.hp for u in (left, right)}
        for s in reversed(outcome.strikes):           # reconstroi o HP antes de cada golpe
            hp[s.attacker] += getattr(s, "reflected", 0)  # Escudo Refletor: o atacante perdeu HP depois
            hp[s.defender] = s.defender_hp_after + s.damage
        beats = []
        for s in outcome.strikes:
            prefix = tr('Contra-ataque!') if s.is_counter else (tr('Ataque duplo!') if s.is_double else "")
            kind = "miss" if not s.hit else ("crit" if s.crit else "hit")
            blocked = kind == "hit" and is_block(s.damage, s.defender.character.stats.max_hp)
            label = {"miss": tr('Esquivou!'), "crit": tr('Critico! {damage}', damage=s.damage),
                     "hit": tr('Defendeu! {damage}', damage=s.damage) if blocked else str(s.damage)}[kind]
            impact = "block" if blocked else kind
            proj = ranged.weapon_projectile(s.attacker, s.attacker.pos, s.defender.pos)
            beats.append(Beat(side[s.attacker], kind, s.damage, s.defender_hp_after, f"{prefix} {label}".strip(),
                              swing_for(s.attacker), impact, s.killed, s.is_counter or s.is_double,
                              projectile=proj, dist=distance(s.attacker.pos, s.defender.pos)))
        ambush = getattr(outcome, "revealed", False)
        cs = cls(screen_size, hud, sprites, battle_map, left, right, beats, {"left": hp[left], "right": hp[right]},
                 tr('{name} ataca {name2} das sombras!', name=attacker.name, name2=defender.name) if ambush else tr('{name} ataca {name2}!', name=attacker.name, name2=defender.name))
        cs.ambush_side = side[attacker] if ambush else None     # sai da fumaca: translucido ate o golpe
        return cs

    @classmethod
    def from_spell(cls, screen_size, hud, sprites, battle_map, outcome: SpellOutcome,
                   caster: BattleUnit) -> BattleCutscene | None:
        if outcome.kind != "damage" or not outcome.effects:
            return None
        first = outcome.effects[0]
        left, right = (first.target, caster) if caster.team == "ally" else (caster, first.target)
        caster_side = "right" if caster is right else "left"
        hp_start = {caster: caster.character.hp + sum(getattr(e, "reflected", 0) for e in outcome.effects)}
        for e in outcome.effects:
            hp_start.setdefault(e.target, e.hp_after + e.amount)
        extra = len(outcome.effects) - 1
        title = f"{caster.name}: {outcome.spell_name} {outcome.spell_level}!" + (tr('  (+{extra} alvos)', extra=extra) if extra else "")
        strike = outcome.style == "strike"                  # tecnica de golpe: avanca e bate em cada alvo
        beats: list[Beat] = []
        for n, e in enumerate(outcome.effects):
            if n:                                           # corte de velocidade ate o proximo alvo
                beats.append(Beat(caster_side, "dash", 0, e.hp_after, "", "swing_fist" if strike else None,
                                  target=e.target, follow=not strike))
            beats += cls._effect_beats(outcome, caster, caster_side, e, follow=n > 0 and not strike)
        return cls(screen_size, hud, sprites, battle_map, left, right, beats, hp_start, title)

    @staticmethod
    def _effect_beats(outcome: SpellOutcome, caster: BattleUnit, caster_side: str, e, follow: bool) -> list[Beat]:
        """Golpes de uma tecnica/magia sobre um alvo. follow=True: magia de area ja conjurada (so o efeito cai)."""
        target = e.target
        kind = "hit" if outcome.style == "strike" else "spell"
        effect = vfx.TECH_VFX.get(outcome.spell_id) if outcome.style == "strike" else vfx.SPELL_VFX.get(outcome.spell_id)
        dist = distance(caster.pos, target.pos)
        proj = ranged.SPELL_PROJECTILE_BY_SPELL.get(outcome.spell_id, ranged.SPELL_PROJECTILE.get(effect)) \
            if dist >= 2 and not follow and effect else None
        weapon_tech = outcome.style == "strike" and caster.character.weapon is not None \
            and caster.character.weapon.type != "fist"            # tecnica de arma (ladino): golpe/tiro da arma
        label = str(e.amount)
        if weapon_tech:
            if getattr(e, "crit", False):
                kind, label = "crit", tr('Critico! {damage}', damage=e.amount)
            proj = ranged.weapon_projectile(caster, caster.pos, target.pos) if dist >= 2 else None
        swing = swing_for(caster) if weapon_tech else TECH_SWING.get(outcome.spell_id, STYLE_SWING.get(outcome.style, "cast"))
        if follow:
            swing = None
        tech = outcome.spell_id if outcome.spell_id in TECH_POSES else None
        fx_on_hit = ranged.SPELL_IMPACT.get(effect, effect) if proj else effect
        if getattr(e, "dodged", False):                     # Foco Total: o alvo esquiva da tecnica fisica
            return [Beat(caster_side, "miss", 0, e.hp_after, tr('Esquivou!'), swing, "miss", False,
                         projectile=proj, dist=dist, tech=tech, target=target, follow=follow)]
        if len(getattr(e, "strikes", ())) > 1:              # Golpe Duplo: um golpe por vez, cada um com seu critico
            beats = []
            for i, (amount, crit, hp_after) in enumerate(e.strikes):
                k = "crit" if crit else "hit"
                text = tr('Critico! {damage}', damage=amount) if crit else str(amount)
                last = i == len(e.strikes) - 1
                beats.append(Beat(caster_side, k, amount, hp_after, text, swing, k, e.killed and last, alert=i > 0,
                                  vfx=fx_on_hit, projectile=proj, dist=dist, tech=tech, target=target))
            return beats
        return [Beat(caster_side, kind, e.amount, e.hp_after, label, swing,
                     SPELL_SOUND.get(outcome.spell_id, "fire"), e.killed,
                     vfx=fx_on_hit, projectile=proj, dist=dist, tech=tech, target=target, follow=follow)]

    # ---------- ciclo ----------
    @property
    def total(self) -> float:
        end = self.starts[-1] + self.beats[-1].length if self.beats else INTRO
        return end + OUTRO

    @property
    def results_at(self) -> float:
        """Fim da animacao, antes do derrotado esmaecer: onde a cena para para mostrar o resultado."""
        return self.total - OUTRO

    def skip(self) -> None:
        self.done = True

    def play_summary(self) -> None:
        """Tela lateral desligada: so o som do primeiro impacto (e da derrota, se houver)."""
        impacts = [b.impact for b in self.beats if b.impact]
        SFX.play(impacts[0] if impacts else None)
        if any(b.killed for b in self.beats):
            SFX.play("kill")

    def update(self, dt: float) -> None:
        prev_t = self.t
        self.t += dt
        for when, name in self.sounds:
            if prev_t < when <= self.t:
                SFX.play(name)
        for i, beat in enumerate(self.beats):
            if beat.kind == "dash":
                continue
            start = self.starts[i] + beat.hit_at
            target = beat.target
            if prev_t < start <= self.t:
                self._hp_from[target] = self._hp.get(target, 0.0)
            if start <= self.t <= start + IMPACT:
                k = (self.t - start) / IMPACT
                self._hp[target] = self._hp_from[target] + (beat.hp_after - self._hp_from[target]) * k
            elif self.t > start + IMPACT:
                self._hp[target] = beat.hp_after
        for side in ("left", "right"):
            self.hp_shown[side] = self._hp.get(self._unit(side), 0.0)
        if self.t >= self.total:
            self.done = True

    def _current(self) -> tuple[int, float] | None:
        if self.t < INTRO:
            return None
        for i in range(len(self.beats) - 1, -1, -1):
            if self.t >= self.starts[i]:
                if self.t - self.starts[i] >= self.beats[i].length:
                    return None
                return i, self.t - self.starts[i]
        return None

    def _unit(self, side: str) -> BattleUnit:
        """Quem esta neste lado agora: com varios alvos, troca no meio do corte de velocidade."""
        unit = self.units[side]
        for start, b in zip(self.starts, self.beats):
            if start > self.t:
                break
            if _other(b.actor_side) == side and (b.kind != "dash" or self.t >= start + DASH / 2):
                unit = b.target
        return unit

    # ---------- desenho ----------
    def _shot(self, i: int) -> ranged.RangedShot:
        if i not in self._shots:
            beat = self.beats[i]
            target = _other(beat.actor_side)

            def fighter(side):
                unit = beat.target if side == target else self.units[side]
                terrain = self.map.terrain_at(unit.pos).id
                return ranged.Fighter(self.sprites.id_for(unit.character), unit.team, side,
                                      GROUND.get(terrain, GROUND["plain"]), terrain)
            result = "miss" if beat.kind == "miss" else ("crit" if beat.kind == "crit" else "hit")
            self._shots[i] = ranged.RangedShot((self.w, self.h), self.sprites, fighter(beat.actor_side), fighter(target),
                                               beat.projectile, beat.dist, result, beat.label,
                                               beat.vfx if beat.kind != "miss" else None, SCALE, beat.killed)
        return self._shots[i]

    def draw(self, screen: pygame.Surface) -> None:
        w, h = self.w, self.h
        current = self._current()
        if current and self.beats[current[0]].projectile:      # golpe a distancia: camera segue o projetil
            i, bt = current
            self._shot(i).draw(screen, bt)
            self._title(screen)
            self._status(screen, "left", 16)
            self._status(screen, "right", w - 16 - 260)
            return
        ground_y = int(h * 0.62)
        from presentation import backdrops
        terr = {side: self.map.terrain_at(self._unit(side).pos).id for side in ("left", "right")}
        dash = current if current and self.beats[current[0]].kind == "dash" else None
        dash_u = dash[1] / DASH if dash else 0.0
        dash_side = _other(self.beats[dash[0]].actor_side) if dash else None
        drawn = False
        if dash:                                    # corte: o cenario corre em direcao ao proximo alvo
            ease = dash_u * dash_u * (3 - 2 * dash_u)
            cam = ease * w * 1.6 * (-1 if dash_side == "left" else 1)
            drawn = backdrops.draw_scroll(screen.subsurface((0, 0, w, h)), terr["left"], terr["right"], cam,
                                          lambda x: max(0.0, min(1.0, (x - w / 2) / 120 + 0.5)))
        if not drawn and not backdrops.draw_split(screen.subsurface((0, 0, w, h)), terr["left"], terr["right"]):
            for y in range(ground_y):                       # sem fundo ilustrado: ceu em degrade
                k = y / ground_y
                pygame.draw.line(screen, (int(90 + 80 * k), int(140 + 70 * k), int(220 - 20 * k)), (0, y), (w, y))
            for side, x0 in (("left", 0), ("right", w // 2)):
                base, detail = GROUND.get(terr[side], GROUND["plain"])
                pygame.draw.rect(screen, base, (x0, ground_y, w // 2, h - ground_y))
                self._decor(screen, terr[side], x0, ground_y, detail)
            pygame.draw.line(screen, (30, 30, 40), (w // 2, ground_y), (w // 2, h), 2)

        current = self._current()
        slide = min(1.0, self.t / INTRO)
        for side in ("left", "right"):
            unit = self._unit(side)
            face_left = side == "right"
            pose_idx, offset_x, flash = self._pose(side, current), 0, False
            cx = int(w * (0.27 if side == "left" else 0.73))
            cx += int((1 - slide) * (-w * 0.4 if side == "left" else w * 0.4))
            if current and self.beats[current[0]].kind != "dash":
                i, bt = current
                beat = self.beats[i]
                if beat.actor_side == side and beat.kind != "spell" and bt < LUNGE:
                    offset_x = int(60 * (bt / LUNGE)) * (1 if side == "left" else -1)
                elif beat.actor_side == side and beat.kind != "spell" and bt < LUNGE + STRIKE_HOLD:
                    offset_x = 60 * (1 if side == "left" else -1)
                elif beat.actor_side != side and LUNGE <= bt < LUNGE + 0.15 and beat.kind != "miss":
                    flash = True
                if beat.actor_side != side and beat.kind != "miss" and LUNGE <= bt < LUNGE + IMPACT:
                    k = 1 - (bt - LUNGE) / IMPACT
                    offset_x += int(SHAKE * k) * (1 if int(bt * 40) % 2 else -1)   # tremor ao receber dano
                elif beat.actor_side != side and beat.kind == "miss" and LUNGE <= bt < LUNGE + IMPACT:
                    offset_x = 30 * (-1 if side == "left" else 1)  # esquiva
            alpha = 255
            if dash and side == dash_side:          # o alvo anterior fica para tras; o proximo chega pela borda
                inward = 1 if side == "left" else -1
                if dash_u < 0.5:                    # some no rastro da corrida, sem cruzar o atacante
                    offset_x += int(w * 0.08 * (dash_u / 0.5)) * inward
                    alpha = int(255 * max(0.0, 1 - dash_u / 0.35))
                else:
                    u = (dash_u - 0.5) / 0.5
                    offset_x -= int(w * 0.6 * (1 - u) ** 2) * inward
            img = self.sprites.pose(self.sprites.id_for(unit.character), unit.team, pose_idx, face_left, SCALE)
            from core.combat.flight import airborne
            flying = airborne(unit) and self.hp_shown[side] > 0      # no ar (derrotado: cai no chao)
            lift = 30 + int(5 * math.sin(self.t * 3)) if flying else 0
            sw, sh, sa = (84, 18, 60) if flying else (120, 26, 90)
            shadow = pygame.Surface((sw, sh), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, sa), shadow.get_rect())
            screen.blit(shadow, (cx - sw // 2, ground_y + 40 + (26 - sh) // 2))
            rect = img.get_rect(midbottom=(cx + offset_x, ground_y + 56 - lift))
            if side == self.ambush_side and self.beats and self.t < self.starts[0] + LUNGE:
                img = img.copy()
                img.set_alpha(110)
            if unit.character.hp <= 0 and self.t > self.total - OUTRO and self.hp_shown[side] <= 0:
                img = img.copy()
                img.set_alpha(max(0, int(255 * (1 - (self.t - (self.total - OUTRO)) / OUTRO))))
            elif alpha < 255:
                img = img.copy()
                img.set_alpha(alpha)
            screen.blit(img, rect)
            if flash:
                white = img.copy()
                white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
                screen.blit(white, rect)
            if current:
                self._effects(screen, side, rect, *current)
            self._rects[side] = rect

        if dash:
            _speed_lines(screen, self.t, math.sin(math.pi * dash_u))
        if current:
            self._spell_vfx(screen, *current)
        self._title(screen)
        self._status(screen, "left", 16)
        self._status(screen, "right", w - 16 - 260)

    def _pose(self, side: str, current: tuple[int, float] | None) -> int:
        """Qual quadro da tira cada lado mostra neste instante."""
        idle = POSE_BREATH if int(self.t * 3) % 2 else POSE_IDLE
        # ja caiu em um golpe anterior (ou neste) -> fica derrotado
        shown = self._unit(side)
        if current:
            i, bt = current
            for j in range(i + 1):
                beat = self.beats[j]
                if beat.target is shown and beat.kind not in ("miss", "dash") and beat.hp_after <= 0 \
                        and (j < i or bt >= LUNGE + IMPACT):
                    return POSE_DEFEATED
        elif self.t >= INTRO and any(
                b.kind not in ("miss", "dash") and b.hp_after <= 0 and b.target is shown for b in self.beats):
            return POSE_DEFEATED
        if not current:
            return idle
        i, bt = current
        beat = self.beats[i]
        if beat.kind == "dash":                   # correndo ate o proximo alvo (magia: segue conjurando)
            if beat.actor_side == side:
                return POSE_SPECIAL if beat.follow else POSE_RUN
            return idle
        if beat.actor_side == side:
            tech = TECH_POSES.get(beat.tech) if beat.tech else None
            if beat.kind == "spell":
                if tech:                                  # concentra, grita (rajada) e fecha a postura
                    if bt < LUNGE * 0.7:
                        return tech[0]
                    if bt < LUNGE + IMPACT:
                        return tech[1]
                    return tech[2] if bt < LUNGE + IMPACT + 0.25 else idle
                return POSE_SPECIAL if bt < LUNGE + IMPACT or beat.follow else idle
            if tech:
                windup, strike, follow = tech
            else:
                windup, strike, follow = POSE_WINDUP, POSE_STRIKE, POSE_FOLLOW
                if self.sprites.has_tech(self.sprites.id_for(self.units[side].character)):
                    follow = TECH_GUARD                   # monge: o chute fica so para o Mawashi Geri
            if bt < LUNGE:
                return windup
            if bt < LUNGE + STRIKE_HOLD:
                return strike
            if bt < LUNGE + IMPACT:
                return follow
            return idle
        # alvo
        if LUNGE <= bt < LUNGE + IMPACT:
            return POSE_CROUCH if beat.kind == "miss" else POSE_HURT
        return idle

    def _decor(self, screen, terrain, x0, gy, color) -> None:
        if terrain == "forest":
            for i in range(4):
                x = x0 + 30 + i * 80
                pygame.draw.rect(screen, (90, 64, 36), (x - 3, gy - 30, 6, 30))
                pygame.draw.circle(screen, color, (x, gy - 38), 20)
        elif terrain == "mountain":
            for i in range(2):
                x = x0 + 60 + i * 170
                pygame.draw.polygon(screen, color, [(x - 70, gy), (x, gy - 120), (x + 70, gy)])
                pygame.draw.polygon(screen, (236, 236, 240), [(x, gy - 120), (x - 16, gy - 92), (x + 16, gy - 92)])
        elif terrain in ("shallow_water", "deep_water"):
            for i in range(6):
                y = gy + 20 + i * 18
                pygame.draw.line(screen, color, (x0 + 20 + (i % 2) * 30, y), (x0 + 120 + (i % 2) * 30, y), 2)
        elif terrain == "village":
            x = x0 + self.w // 4
            pygame.draw.rect(screen, (220, 200, 160), (x - 150, gy - 60, 70, 60))
            pygame.draw.polygon(screen, (170, 60, 50), [(x - 160, gy - 58), (x - 115, gy - 95), (x - 70, gy - 58)])
        elif terrain == "road":
            pygame.draw.rect(screen, color, (x0, gy + 30, self.w // 2, 40))

    def _effects(self, screen, side, rect, i, bt) -> None:
        beat = self.beats[i]
        if beat.kind == "dash":
            return
        if beat.actor_side == side:
            if beat.kind == "spell" and bt < LUNGE + IMPACT and not beat.tech and not beat.follow:   # aura de conjuracao no lancador
                r = 20 + int(30 * (bt / (LUNGE + IMPACT)))
                pygame.draw.circle(screen, self.spell_color, rect.center, r, 3)
            return
        if bt >= LUNGE:
            k = (bt - LUNGE) / (IMPACT + BEAT_PAUSE)
            if beat.kind == "spell" and bt < LUNGE + IMPACT and not beat.vfx:
                for j in range(6):
                    rr = int(10 + 50 * k) + j * 6
                    pygame.draw.circle(screen, self.spell_color, rect.center, rr, 2)
            color = {"miss": COLORS["muted"], "crit": COLORS["crit"]}.get(beat.kind, COLORS["bad"])
            surf = self.big.render(beat.label, True, color)
            shadow = self.big.render(beat.label, True, (0, 0, 0))
            pos = surf.get_rect(midbottom=(rect.centerx, rect.top - int(20 * k)))
            screen.blit(shadow, pos.move(2, 2))
            screen.blit(surf, pos)

    VFX_START = LUNGE - 0.12          # o efeito comeca um pouco antes do impacto e dura ate a pausa
    VFX_LEN = IMPACT + BEAT_PAUSE + 0.12

    def _spell_vfx(self, screen, i, bt) -> None:
        """Efeito da magia (fogo, gelo, raio, dreno...) por cima dos lutadores."""
        beat = self.beats[i]
        if not beat.vfx or beat.kind in ("miss", "dash"):
            return
        k = (bt - self.VFX_START) / self.VFX_LEN
        if not 0 <= k <= 1:
            return
        idx = min(vfx.N - 1, int(k * vfx.N))
        target = "left" if beat.actor_side == "right" else "right"
        trect, crect = self._rects.get(target), self._rects.get(beat.actor_side)
        if trect is None or crect is None:
            return
        if beat.vfx == "drain":                  # do alvo ate o conjurador
            img = vfx.frame("drain", idx, scale=SCALE, flip=target == "right")
            span = abs(crect.centerx - trect.centerx) + vfx.W * SCALE
            img = pygame.transform.scale(img, (span, img.get_height()))
            x = min(trect.centerx, crect.centerx) - vfx.W * SCALE // 2
            screen.blit(img, (x, trect.bottom - img.get_height() + 4))
            return
        img = vfx.frame(beat.vfx, idx, scale=SCALE, flip=beat.actor_side == "right")
        screen.blit(img, img.get_rect(midbottom=(trect.centerx, trect.bottom + 4)))
        if beat.vfx == "bolt":
            a = vfx.bolt_flash(k)
            if a:
                flash = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
                flash.fill((255, 255, 255, a))
                screen.blit(flash, (0, 0))

    def _title(self, screen) -> None:
        surf = self.hud.title.render(self.title, True, COLORS["text"])
        box = surf.get_rect(midtop=(self.w // 2, 14)).inflate(24, 14)
        self.hud.box(screen, box)
        screen.blit(surf, surf.get_rect(center=box.center))

    def _status(self, screen, side, x) -> None:
        unit = self._unit(side)
        ch = unit.character
        box = pygame.Rect(x, self.h - 84, 260, 68)
        self.hud.box(screen, box)
        self.hud.text(screen, tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), (box.x + 12, box.y + 10))
        hp = max(0, round(self.hp_shown[side]))
        self.hud.text(screen, tr('HP {hp}/{max_hp}', hp=hp, max_hp=ch.stats.max_hp), (box.x + 12, box.y + 36))
        self.hud.bar(screen, pygame.Rect(box.x + 110, box.y + 40, 136, 10), hp / max(1, ch.stats.max_hp),
                     COLORS["hp"])


def _other(side: str) -> str:
    return "left" if side == "right" else "right"


def _speed_lines(screen: pygame.Surface, t: float, intensity: float) -> None:
    """Linhas de velocidade horizontais (mesmo visual do trajeto dos projeteis em presentation/ranged.py)."""
    if intensity <= 0.05:
        return
    w, h = screen.get_size()
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    r = random.Random(int(t * 40))
    for _ in range(int(14 + 22 * intensity)):
        y = r.randint(20, h - 20)
        ln = r.randint(80, 260) * (0.5 + intensity)
        x = r.randint(-100, w)
        a = int(r.randint(80, 170) * intensity)
        pygame.draw.line(layer, (255, 255, 255, a), (x, y), (x + ln, y), r.choice((2, 2, 3)))
    screen.blit(layer, (0, 0))
