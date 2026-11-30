"""Cena de batalha: turnos por agilidade, acoes do jogador, IA inimiga, tela lateral, camera.

Somente apresentacao/entrada: as regras vem de `core.*` (o controlador e `core.turns.Battle`).
Turno do jogador:  PLAYER_MOVE -> WALKING -> ACTION_MENU -> (ATTACK_TARGET | SPELL_MENU -> SPELL_TARGET
                   | ITEM_MENU -> ITEM_TARGET) -> [CUTSCENE]
Turno da IA:       ENEMY_THINK -> ENEMY_WALK -> [CUTSCENE] -> ENEMY_RESULT
A cena pede coisas ao `Game` via `self.request`: "next", "retry", "quicksave", "quickload".
"""
from __future__ import annotations

from core.i18n import tr

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto

import math

import pygame
from pytmx.util_pygame import load_pygame

from core.characters import XP_PER_LEVEL, can_promote, gain_xp, known_spells, promote
from core.combat import (
    affinity_active,
    AttackOutcome, BattleUnit, ItemOutcome, SpellOutcome, attack_forecast, attack_targets,
    cells_in_range, distance, item_targets, spell_affected_units, spell_area, spell_damage, spell_heal,
    weapon_range,
)
from core.events import BattleDefinition
from core.terrain import MoveRange, Pos
from core.turns import VICTORY, AIPlan, Battle, TurnStart
from presentation.battle_cutscene import BattleCutscene
from presentation.hud import COLORS, PANEL_H, Hud, Popup
from core.combat import stealth
from presentation.sfx import SFX, SPELL_SOUND
from presentation import vfx
from presentation.sprites import POSE_DEFEATED, POSE_HURT, SpriteBank

VIEW_W, VIEW_H = 20, 15          # casas visiveis (camera)
CAMERA_MARGIN = 3
HURT_SECONDS = 0.5   # pose de dano no mapa apos um golpe
MOVE_STEP_SECONDS = 0.07
LOG_SECONDS_BASE = 2.5
LOG_SECONDS_PER_LINE = 0.8
ENEMY_THINK_SECONDS = 0.45
ENEMY_RESULT_BASE = 0.9
ENEMY_RESULT_PER_LINE = 0.35
INTRO_SECONDS = 4.0

DIRS = {pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0)}
CONFIRM = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE)
CANCEL = (pygame.K_x, pygame.K_ESCAPE, pygame.K_BACKSPACE)

BUFF_NAME = {"attack": tr('ataque'), "defense": tr('defesa'), "agility": tr('agilidade'), "stealth": tr('critico (furtiva)'),
             "focus": tr('foco total'), "chant": tr('Cetal Ice')}
BUFF_SHORT = {"attack": "ATQ", "defense": "DEF", "agility": "AGI", "stealth": "CRIT"}
__all__ = ["BattleScene", "PANEL_H", "VIEW_W", "VIEW_H", "Settings"]


@dataclass
class Settings:
    animations: bool = True   # tela de batalha lateral


class Mode(Enum):
    INTRO = auto()
    PLAYER_MOVE = auto()
    WALKING = auto()
    ACTION_MENU = auto()
    ATTACK_TARGET = auto()
    SPELL_MENU = auto()
    SPELL_TARGET = auto()
    ITEM_MENU = auto()
    ITEM_TARGET = auto()
    SYNC_PARTNER = auto()
    SYNC_TARGET = auto()
    CUTSCENE = auto()
    ENEMY_THINK = auto()
    ENEMY_WALK = auto()
    ENEMY_RESULT = auto()
    GAME_OVER = auto()


HELP = {
    Mode.INTRO: tr('Z: comecar'),
    Mode.PLAYER_MOVE: tr('Z: mover  C: ficha  A: animacoes  F5: salvar  F9: carregar'),
    Mode.ACTION_MENU: tr('Cima/Baixo: escolher  Z: confirmar  X: desfazer'),
    Mode.ATTACK_TARGET: tr('Setas: trocar alvo  Z: atacar  X: voltar'),
    Mode.SYNC_PARTNER: tr('Cima/Baixo: parceiro  Z: confirmar  X: voltar'),
    Mode.SYNC_TARGET: tr('Setas: trocar alvo  Z: ataque sincrono!  X: voltar'),
    Mode.SPELL_MENU: tr('Cima/Baixo: magia  Esq/Dir: nivel  Z: confirmar  X: voltar'),
    Mode.SPELL_TARGET: tr('Setas: mirar  Z: lancar  X: voltar'),
    Mode.ITEM_MENU: tr('Cima/Baixo: escolher  Z: confirmar  X: voltar'),
    Mode.ITEM_TARGET: tr('Setas: trocar alvo  Z: usar  X: voltar'),
    Mode.CUTSCENE: tr('Z: pular'),
    Mode.GAME_OVER: tr('Z: continuar'),
}


class BattleScene:
    def __init__(self, battle: Battle, defn: BattleDefinition, sprites: SpriteBank, settings: Settings,
                 resume: bool = False):
        self.battle = battle
        self.defn = defn
        from presentation import backdrops
        backdrops.set_battle(defn.scale_as or defn.id)
        self.map = battle.map
        self.catalog = battle.catalog
        self.rng = battle.rng
        self.sprites = sprites
        self.settings = settings
        self.tmx = load_pygame(str(defn.map_path))
        self.tile = self.tmx.tilewidth
        self.view_w, self.view_h = min(VIEW_W, self.map.width), min(VIEW_H, self.map.height)
        self.hud = Hud(self.view_px)
        from presentation import map_paint
        self._unit_shadow = None
        if map_paint.enabled(defn.map_path):
            self._unit_shadow = pygame.Surface((self.tile - 8, 9), pygame.SRCALPHA)
            pygame.draw.ellipse(self._unit_shadow, (0, 0, 0, 70), self._unit_shadow.get_rect())
        self.map_surface = self._prerender_map()
        self.request: str | None = None

        self.mode = Mode.INTRO
        self.cursor: Pos = (0, 0)
        self.camera: Pos = (0, 0)
        self.clock = 0.0
        self.move_range: MoveRange | None = None
        self.walking: list[Pos] = []
        self.walk_timer = 0.0
        self.timer = 0.0
        self.ai_plan: AIPlan | None = None
        self.cutscene: BattleCutscene | None = None
        self.result_box = None                 # resultado da acao por cima da tela lateral (presentation/result_box.py)
        self.result_shown = False
        self._pending_results: tuple[list, bool] = ([], False)
        self._level_up_sfx = False
        self._after_cutscene: Callable[[], None] | None = None

        self.menu_items: list[tuple[str, bool, str]] = []   # (texto, habilitado, chave)
        self.menu_index = 0
        self.targets: list[BattleUnit] = []
        self.target_index = 0
        self.spell_options: list[tuple[str, int]] = []      # (spell_id, nivel maximo conhecido): 1 linha por magia
        self.spell_levels: dict[str, int] = {}              # nivel escolhido (Esq/Dir) de cada magia do menu
        self.spell_choice: tuple[str, int] | None = None
        self.map_effects: list[list] = []          # [posicao, efeito, tempo] (vfx no mapa)
        self.spell_cells: set[Pos] = set()
        self.item_slot = 0

        self.show_sheet = False
        self.log_lines: list[str] = []
        self.log_timer = 0.0
        self.popups: list[Popup] = []
        self.hurt: dict[BattleUnit, float] = {}   # unidade -> tempo restante da pose de dano no mapa

        if resume:
            self._begin_turn(self.battle.resume())
            self._log([tr('Jogo carregado.')])
        else:
            self.timer = INTRO_SECONDS
            leader = next((u for u in battle.units if u.team == "ally"), None)
            self.cursor = leader.pos if leader else (0, 0)
        self._follow(self.cursor, snap=True)

    # ================= consultas =================
    @property
    def view_px(self) -> tuple[int, int]:
        return self.view_w * self.tile, self.view_h * self.tile

    @property
    def active(self) -> BattleUnit | None:
        return self.battle.current

    def living(self) -> list[BattleUnit]:
        return self.battle.living()

    def unit_at(self, pos: Pos) -> BattleUnit | None:
        return next((u for u in self.living() if u.pos == pos), None)

    def focused_unit(self) -> BattleUnit | None:
        if self.mode in (Mode.ATTACK_TARGET, Mode.ITEM_TARGET, Mode.SYNC_TARGET) and self.targets:
            return self.targets[self.target_index]
        return self.unit_at(self.cursor) or self.active

    def castable(self, unit: BattleUnit) -> list[tuple[str, int]]:
        """Magias usaveis agora: uma entrada por magia, com o nivel maximo conhecido (o nivel e escolhido no menu)."""
        from core.combat.techniques import usable_spells
        known = usable_spells(unit, self.catalog, known_spells(unit.character, self.catalog), self.map)
        return list(known.items())

    def _default_level(self, spell_id: str, max_lv: int) -> int:
        """Nivel inicial no menu: o mais forte que da para pagar (senao o 1)."""
        from core.combat.skill_points import can_pay
        spell = self.catalog.get_spell(spell_id)
        return next((lv for lv in range(max_lv, 0, -1) if can_pay(self.active, spell.level(lv).mp)), 1)

    def notify(self, text: str) -> None:
        self._log([text])

    # ================= camera =================
    def _follow(self, pos: Pos, snap: bool = False) -> None:
        cx, cy = self.camera
        if snap:
            cx, cy = pos[0] - self.view_w // 2, pos[1] - self.view_h // 2
        m = CAMERA_MARGIN
        if pos[0] < cx + m:
            cx = pos[0] - m
        elif pos[0] > cx + self.view_w - 1 - m:
            cx = pos[0] - self.view_w + 1 + m
        if pos[1] < cy + m:
            cy = pos[1] - m
        elif pos[1] > cy + self.view_h - 1 - m:
            cy = pos[1] - self.view_h + 1 + m
        cx = max(0, min(cx, self.map.width - self.view_w))
        cy = max(0, min(cy, self.map.height - self.view_h))
        self.camera = (cx, cy)

    # ================= turnos =================
    def _flush_battle_events(self) -> list[str]:
        """Eventos do Pacto dos Ossos (marionete erguida / explosao) viram linhas do registro e marcas no mapa."""
        lines = []
        for ev in self.battle.events:
            if ev[0] == "puppet_rise":
                _, unit, turns = ev
                lines.append(tr('{name} se ergue como marionete por {turns} turnos!', name=unit.name, turns=turns))
                self._popup(unit, tr("MARIONETE"), (190, 120, 245))
            elif ev[0] == "puppet_explode":
                _, unit, stunned = ev
                lines.append(tr('A marionete {name} desaba e explode!', name=unit.name))
                self.map_effects.append([unit.pos, "drain_hit", 0.0])
                SFX.play("drain")
                for u in stunned:
                    lines.append(tr('{name} fica atordoado por {turns} turno(s)!', name=u.name, turns=1))
                    self._popup(u, tr("ATORDOADO"), COLORS["muted"])
            elif ev[0] == "kill_xp":                 # queda sem golpe final: XP de abate de quem causou dano
                lines.extend(self._level_lines(ev[2]))
        self.battle.events.clear()
        return lines

    def update_events(self) -> None:
        """Explosao de marionete derrubada no meio de uma acao: acrescenta ao registro atual."""
        if self.battle.events:
            self._log(self.log_lines + self._flush_battle_events())

    def _begin_turn(self, ts: TurnStart | None) -> None:
        self._reset_selection()
        if ts is None:
            self._game_over()
            return
        if ts.puppet_end:                          # marionete chegou ao fim: desabou no inicio do turno dela
            self._log(self._flush_battle_events())
            self._begin_turn(self.battle.end_turn())
            return
        lines = [tr('Rodada {round}!', round=ts.round)] if ts.new_round else []
        if ts.regen:
            lines.append(tr('{name} recupera {regen} HP na {name2}.', name=ts.unit.name, regen=ts.regen, name2=self.map.terrain_at(ts.unit.pos).name))
            self._popup(ts.unit, f"+{ts.regen}", COLORS["good"])
        for stat in getattr(ts, "buffs_ended", ()):
            if stat == "poison":
                lines.append(tr('O veneno em {name} passou.', name=ts.unit.name))
            elif stat == "immune":
                lines.append(tr('A protecao do antidoto em {name} acabou.', name=ts.unit.name))
            elif stat == "ward":
                lines.append(tr('A protecao da agua benta em {name} acabou.', name=ts.unit.name))
            elif stat == "stealth":
                lines.append(tr('A fumaca se dissipou: {name} esta visivel de novo.', name=ts.unit.name))
            else:
                lines.append(tr('O bonus de {get} de {name} acabou.', get=BUFF_NAME.get(stat, stat), name=ts.unit.name))
        if getattr(ts, "cleansed", False):
            lines.append(tr('O Cetal Ice limpa o veneno e o sangramento de {name}.', name=ts.unit.name))
            self._popup(ts.unit, tr("CURADO"), COLORS["good"])
        if getattr(ts, "poison", 0):
            lines.append(tr('{name} sofre {poison} de dano do veneno.', name=ts.unit.name, poison=ts.poison))
            self._popup(ts.unit, f"-{ts.poison}", COLORS["bad"])
        if getattr(ts, "gear_hp", 0):
            lines.append(tr('{name} regenera {gear_hp} HP (equipamento).', name=ts.unit.name, gear_hp=ts.gear_hp))
            self._popup(ts.unit, f"+{ts.gear_hp}", COLORS["good"])
        if getattr(ts, "gear_mp", 0):
            lines.append(tr('{name} recupera {gear_mp} MP (equipamento).', name=ts.unit.name, gear_mp=ts.gear_mp))
        if getattr(ts, "bleed", 0):
            lines.append(tr('{name} sangra e perde {bleed} HP.', name=ts.unit.name, bleed=ts.bleed))
            self._popup(ts.unit, f"-{ts.bleed}", COLORS["bad"])
        if getattr(ts, "aura", 0):
            lines.append(tr('{name} recupera {aura} HP pela aura de cura (clerigo/bardo).', name=ts.unit.name, aura=ts.aura))
            self._popup(ts.unit, f"+{ts.aura}", COLORS["good"])
        if getattr(ts, "hazard", 0):
            lines.append(tr('{name} perde {hazard} HP no terreno ({name2}).', name=ts.unit.name, hazard=ts.hazard, name2=self.map.terrain_at(ts.unit.pos).name))
            self._popup(ts.unit, f"-{ts.hazard}", COLORS["bad"])
        if getattr(ts, "stunned", False):
            lines.append(tr('{name} esta atordoado e perde o turno!', name=ts.unit.name))
            self._popup(ts.unit, tr("ATORDOADO"), COLORS["muted"])
            self._log(lines)
            self._begin_turn(self.battle.end_turn())
            return
        if lines:
            self._log(lines)
        self.cursor = ts.unit.pos
        if self.battle.is_player_turn:
            self.move_range = self.battle.move_range()
            self.mode = Mode.PLAYER_MOVE
        else:
            self.mode = Mode.ENEMY_THINK
            self.timer = ENEMY_THINK_SECONDS

    def _end_turn(self) -> None:
        self._begin_turn(self.battle.end_turn())

    def _game_over(self) -> None:
        self.mode = Mode.GAME_OVER
        self.log_lines = []

    def _play(self, cutscene: BattleCutscene | None, then: Callable[[], None]) -> None:
        """Mostra a tela lateral (se ligada) e depois segue com `then`."""
        level_up, self._level_up_sfx = self._level_up_sfx, False

        def finish() -> None:
            then()
            if level_up:
                SFX.play("level_up")
        results, hold = self._pending_results
        self._pending_results = ([], False)
        if cutscene and self.settings.animations:
            self.cutscene = cutscene
            self._after_cutscene = finish
            self.mode = Mode.CUTSCENE
            self.result_box, self.result_shown = None, False
            if results:                           # o resultado fica na tela lateral (e sai do registro do mapa)
                from presentation.result_box import ResultBox
                self.result_box = ResultBox(self.hud, results, hold)
                shown = {t for t, _ in results}
                self.log_lines = [l for l in self.log_lines if l not in shown]
        else:
            if cutscene:
                cutscene.play_summary()
            finish()

    def _support_scene(self, caster: BattleUnit, outcome: SpellOutcome):
        """Tela lateral de cura, reforco e ressurreicao (presentation/support_scene.py)."""
        if outcome.kind not in ("heal", "buff", "revive") or not outcome.effects:
            return None
        from presentation.support_scene import SupportBeat, SupportScene
        spell = self.catalog.get_spell(outcome.spell_id)
        level = spell.level(outcome.spell_level)
        effect_vfx = vfx.SPELL_VFX.get(outcome.spell_id)
        beats = []
        for e in outcome.effects:
            hp_after = e.target.character.hp
            if outcome.kind == "revive":
                beats.append(SupportBeat(e.target, "revive", 0, hp_after, tr('Volta a luta! +{amount}', amount=e.amount),
                                         COLORS["good"], "revive", sound="level_up"))
            elif outcome.kind == "heal":
                beats.append(SupportBeat(e.target, "heal", hp_after - e.amount, hp_after, f"+{e.amount}", COLORS["good"],
                                         effect_vfx or "heal", sound=SPELL_SOUND.get(outcome.spell_id, "heal")))
            else:
                stat = spell.buff_stat
                if stat == "stealth":
                    label = tr('Furtiva  {turns} turnos', turns=level.turns)
                elif stat == "reflect":
                    label = tr('Reflete {power}%  {turns} turnos', power=e.amount, turns=level.turns)
                elif stat == "flight":
                    label = tr('No ar!')
                elif stat == "focus":
                    label = tr('Foco Total  {turns} turnos', turns=level.turns)
                elif stat == "chant":
                    label = tr('Aura de cura {power}%  {turns} turnos', power=e.amount, turns=level.turns)
                else:
                    buff = f"+{e.amount}% {BUFF_SHORT.get(stat, stat)}"
                    for extra_stat, pct in spell.extra_buffs:
                        buff += f" {pct:+d}% {BUFF_SHORT.get(extra_stat, extra_stat)}"
                    if level.mov:
                        buff += f" +{level.mov} MOV"
                    label = tr('{buff}  {turns} turnos', buff=buff, turns=level.turns)
                beats.append(SupportBeat(e.target, "buff", hp_after, hp_after, label, COLORS["good"],
                                         effect_vfx if effect_vfx in ("heal", "smoke") else None, stat,
                                         sound=SPELL_SOUND.get(outcome.spell_id, "cast")))
        title = f"{caster.name}: {outcome.spell_name} {outcome.spell_level}!"
        return SupportScene(self._screen_size(), self.hud, self.sprites, self.map, caster, beats, title)

    def _phoenix_scene(self, user: BattleUnit, outcome):
        from presentation.support_scene import SupportBeat, SupportScene
        t = outcome.target
        beat = SupportBeat(t, "revive", 0, t.character.hp, tr('Volta a luta! +{amount}', amount=outcome.amount),
                           COLORS["good"], "revive", sound="level_up")
        return SupportScene(self._screen_size(), self.hud, self.sprites, self.map, user, [beat],
                            tr('{name} usa {item_name}!', name=user.name, item_name=outcome.item_name))

    def _results_at(self) -> float:
        """Instante da tela lateral em que a cena para e o resultado aparece (antes do derrotado sumir)."""
        cs = self.cutscene
        return getattr(cs, "results_at", cs.total)

    def _screen_size(self) -> tuple[int, int]:
        return self.view_px[0], self.view_px[1] + PANEL_H

    # ================= entrada =================
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.mode == Mode.INTRO:
            if event.key in CONFIRM + CANCEL:
                self._begin_turn(self.battle.start())
            return
        if self.mode == Mode.CUTSCENE:
            if event.key in CONFIRM + CANCEL:
                if self.result_box is not None and self.result_shown:
                    self.result_box.confirm()            # proxima pagina / fecha
                elif self.result_box is not None:        # pula a animacao direto para o resultado
                    self.cutscene.t = max(self.cutscene.t, self._results_at())
                    self.cutscene.update(0.0)
                    self.result_shown = True
                else:
                    self.cutscene.skip()
            return
        if self.mode == Mode.GAME_OVER:
            if event.key in CONFIRM:
                self.request = "next" if self.battle.status() == VICTORY else "retry"
            return
        if self.mode in (Mode.WALKING, Mode.ENEMY_THINK, Mode.ENEMY_WALK, Mode.ENEMY_RESULT):
            return
        if self.show_sheet:
            if event.key in CONFIRM + CANCEL + (pygame.K_c,):
                self.show_sheet = False
            return
        if event.key == pygame.K_c and self.mode in (Mode.PLAYER_MOVE, Mode.ATTACK_TARGET, Mode.ITEM_TARGET):
            self.show_sheet = self.focused_unit() is not None
            return
        if event.key == pygame.K_F9:
            self.request = "quickload"
            return
        handler = {
            Mode.PLAYER_MOVE: self._key_move,
            Mode.ACTION_MENU: self._key_action_menu,
            Mode.ATTACK_TARGET: self._key_attack_target,
            Mode.SPELL_MENU: self._key_spell_menu,
            Mode.SPELL_TARGET: self._key_spell_target,
            Mode.ITEM_MENU: self._key_item_menu,
            Mode.ITEM_TARGET: self._key_item_target,
            Mode.SYNC_PARTNER: self._key_sync_partner,
            Mode.SYNC_TARGET: self._key_sync_target,
        }[self.mode]
        handler(event.key)

    def _step_menu(self, key, enabled: list[bool]) -> None:
        """Move a selecao para cima/baixo pulando opcoes desabilitadas."""
        step = -1 if key == pygame.K_UP else 1
        i = self.menu_index
        for _ in range(len(enabled)):
            i = (i + step) % len(enabled)
            if enabled[i]:
                self.menu_index = i
                return

    def _move_cursor(self, key, allowed: set[Pos] | None = None) -> None:
        dx, dy = DIRS[key]
        nxt = (self.cursor[0] + dx, self.cursor[1] + dy)
        if self.map.in_bounds(nxt) and (allowed is None or nxt in allowed):
            self.cursor = nxt

    # ---- PLAYER_MOVE ----
    def _key_move(self, key) -> None:
        if key in DIRS:
            self._move_cursor(key)
        elif key in CONFIRM and self.move_range.can_reach(self.cursor):
            self.walking = self.battle.move_current(self.cursor)[1:]
            self.active.pos = self.battle.turn_origin   # a animacao parte da origem
            self.walk_timer = 0.0
            self.mode = Mode.WALKING
            if not self.walking:
                self._open_action_menu()
        elif key in CANCEL:
            self.cursor = self.active.pos
        elif key == pygame.K_F5:
            self.request = "quicksave"
        elif key == pygame.K_a:
            self.settings.animations = not self.settings.animations
            self._log([tr('Tela de batalha: {v}', v=tr('ligada') if self.settings.animations else tr('desligada'))])
        elif key == pygame.K_l:
            self._debug_give_xp()
        elif key == pygame.K_p:
            self._debug_promote()

    # ---- ACTION MENU ----
    def _magic_label(self, unit: BattleUnit) -> str:
        """Monges usam tecnicas marciais (escalam com o ataque) em vez de magia."""
        spells = unit.character.char_class.spells
        if spells and all(self.catalog.get_spell(s).kind == "buff" and self.catalog.get_spell(s).buff_stat != "stealth"
                          for s in spells):
            return tr('Cancao')
        if spells and all(self.catalog.get_spell(s).level(1).stat == "attack" or self.catalog.get_spell(s).kind in ("heal", "buff")
                          for s in spells) and any(self.catalog.get_spell(s).level(1).stat == "attack" for s in spells):
            return tr('Tecnica')
        return tr('Magia')

    def _open_action_menu(self) -> None:
        self.log_lines = []
        unit = self.active
        self.targets = attack_targets(unit, self.living())
        spells = self.castable(unit)
        from core.combat.skill_points import can_pay
        affordable = any(can_pay(unit, self.catalog.get_spell(s).level(lv).mp) for s, lv in spells)
        attack_label = tr('Atacar')
        if not self.targets and weapon_range(unit)[0] > 1 and any(
                u.is_enemy_of(unit) and distance(u.pos, unit.pos) < weapon_range(unit)[0] for u in self.living()):
            attack_label = tr('Atacar (perto demais)')     # besta/arco: alcance minimo 2
        self.menu_items = [
            (attack_label, bool(self.targets), "attack"),
            (self._magic_label(unit), bool(spells) and affordable, "magic"),
            (tr('Sincrono'), bool(self.battle.sync_options()), "sync"),
            (tr('Item'), bool(unit.character.items), "item"),
            (tr('Ficar'), True, "stay"),
        ]
        if self.defn.encounter:                  # encontro aleatorio: da para tentar fugir
            from core.events.encounter import flee_chance
            self.menu_items.append((tr('Fugir ({flee_chance}%)', flee_chance=flee_chance(self.battle)), True, "flee"))
        self.menu_index = next(i for i, (_, ok, _) in enumerate(self.menu_items) if ok)
        self.mode = Mode.ACTION_MENU

    def _key_action_menu(self, key) -> None:
        if key in (pygame.K_UP, pygame.K_DOWN):
            self._step_menu(key, [ok for _, ok, _ in self.menu_items])
        elif key in CONFIRM:
            _, enabled, action = self.menu_items[self.menu_index]
            if not enabled:
                return
            if action == "attack":
                self.target_index = 0
                self.cursor = self.targets[0].pos
                self.mode = Mode.ATTACK_TARGET
            elif action == "magic":
                self.spell_options = self.castable(self.active)
                self.spell_levels = {sp: self._default_level(sp, mx) for sp, mx in self.spell_options}
                self.menu_index = next(i for i, (sp, _) in enumerate(self.spell_options)
                                       if self._spell_label(sp, self.spell_levels[sp])[1])
                self.mode = Mode.SPELL_MENU
            elif action == "item":
                self.menu_index = 0
                self.mode = Mode.ITEM_MENU
            elif action == "sync":
                self.sync_choices = self.battle.sync_options()
                self.menu_index = 0
                self.mode = Mode.SYNC_PARTNER
            elif action == "flee":
                from core.events.encounter import try_flee
                if try_flee(self.battle):
                    SFX.play("step")
                    self.request = "flee"
                else:
                    SFX.play("cancel")
                    self._log([tr('{name} tenta fugir, mas os inimigos cercam o grupo!', name=self.active.name)])
                    self._popup(self.active, tr('FUGA FALHOU'), COLORS["bad"])
                    self._end_turn()
            else:
                self._end_turn()
        elif key in CANCEL:  # desfaz o movimento, como no SF2
            self.battle.undo_move()
            self.cursor = self.active.pos
            self.move_range = self.battle.move_range()
            self.mode = Mode.PLAYER_MOVE

    def _back_to_menu(self, action: str) -> None:
        self.cursor = self.active.pos
        self._open_action_menu()
        self.menu_index = next(i for i, (*_, a) in enumerate(self.menu_items) if a == action)

    # ---- ATAQUE SINCRONO ----
    def _key_sync_partner(self, key) -> None:
        if key in (pygame.K_UP, pygame.K_DOWN):
            self.menu_index = (self.menu_index + (-1 if key == pygame.K_UP else 1)) % len(self.sync_choices)
        elif key in CONFIRM:
            self.sync_partner, self.sync_combo = self.sync_choices[self.menu_index]
            self.targets = self.battle.sync_targets(self.sync_partner)
            self.target_index = 0
            self.cursor = self.targets[0].pos
            self.mode = Mode.SYNC_TARGET
        elif key in CANCEL:
            self._back_to_menu("sync")

    def _key_sync_target(self, key) -> None:
        if key in DIRS:
            step = -1 if key in (pygame.K_UP, pygame.K_LEFT) else 1
            self.target_index = (self.target_index + step) % len(self.targets)
            self.cursor = self.targets[self.target_index].pos
        elif key in CONFIRM:
            target, partner = self.targets[self.target_index], self.sync_partner
            outcome = self.battle.sync_attack(partner, target)
            self._show_sync(outcome)
            from presentation.sync_scene import SyncScene
            self._play(SyncScene(self._screen_size(), self.sprites, self.map, outcome), self._end_turn)
        elif key in CANCEL:
            self.cursor = self.active.pos
            self.mode = Mode.SYNC_PARTNER

    def _show_sync(self, out) -> None:
        lines = [tr('Ataque sincrono: {name}!  ({name2} + {name3})', name=out.combo.name, name2=out.opener.name, name3=out.finisher.name)]
        for st in out.steps:
            if st.kind in ("spell", "strike"):
                if not st.hit:
                    lines.append(tr('{name} erra o golpe.', name=st.actor.name))
                else:
                    lines.append(tr('{name}{v}: {amount} de dano{v2}', name=st.actor.name, v=' (' + st.label + ')' if st.kind == 'spell' else '', amount=st.amount, v2=tr(' CRITICO!') if st.crit else ''))
            elif st.kind == "song":
                lines.append(tr('{name} canta: {name2} ataca com +{dmg_pct}%!', name=st.actor.name, name2=out.finisher.name, dmg_pct=out.combo.dmg_pct))
        for u, hp in out.healed.items():
            lines.append(tr('{name} recupera {hp} HP.', name=u.name, hp=hp))
            self._popup(u, f"+{hp}", COLORS["good"])
        total = sum(s.amount for s in out.steps if s.kind in ("spell", "strike"))
        if total:
            self._popup(out.target, str(total), COLORS["bad"])
        if out.stunned:
            lines.append(tr('{name} ficou atordoado e perde o proximo turno!', name=out.target.name))
        if out.killed:
            lines.append(tr('{name} foi derrotado!', name=out.target.name))
        lines.append(tr('{v} gastou o proprio turno.', v=out.finisher.name if out.finisher is not self.active else out.opener.name))
        SFX.play("crit")
        lines = lines + self._stage_results(out, [out.target] if out.killed else [])
        self._log(lines)
        return lines

    def _draw_sync_preview(self, screen) -> None:
        from core.combat.formulas import strike_forecast
        c, t = self.sync_combo, self.targets[self.target_index]
        p = self.sync_partner
        fin = p if p.character.char_class.id in c.finisher and self.active.character.char_class.id not in c.finisher else (
            self.active if self.active.character.char_class.id in c.finisher else p)
        fc = strike_forecast(fin, t, self.map, self.living())
        est = round(fc.damage * (1 + c.dmg_pct / 100) * (1.5 if c.crit else 1))
        lines = [(c.name, c.text, COLORS["good"]),
                 (tr('{name} (golpe final)', name=fin.name), tr('~{est} de dano, nunca erra', est=est), COLORS["bad"]),
                 (t.name, tr('HP {hp}/{max_hp}', hp=t.character.hp, max_hp=t.character.stats.max_hp), COLORS["text"])]
        self.hud.spell_preview(screen, tr('Ataque Sincrono'), lines)

    # ---- ATTACK TARGET ----
    def _key_attack_target(self, key) -> None:
        if key in DIRS:
            step = -1 if key in (pygame.K_UP, pygame.K_LEFT) else 1
            self.target_index = (self.target_index + step) % len(self.targets)
            self.cursor = self.targets[self.target_index].pos
        elif key in CONFIRM:
            attacker, target = self.active, self.targets[self.target_index]
            outcome = self.battle.attack(target)
            self._show_attack(attacker, outcome, target)
            self._play(BattleCutscene.from_attack(self._screen_size(), self.hud, self.sprites, self.map,
                                                  outcome, attacker, target), self._end_turn)
        elif key in CANCEL:
            self._back_to_menu("attack")

    # ---- SPELL MENU ----
    def _spell_label(self, spell_id: str, lv: int, max_lv: int = 1) -> tuple[str, bool]:
        spell = self.catalog.get_spell(spell_id)
        level = spell.level(lv)
        from core.combat.skill_points import can_pay, label
        lv_txt = f"< {lv} >" if max_lv > 1 else str(lv)        # Esq/Dir troca o nivel
        return (tr('{name} {lv}   {mp} {res}', name=spell.name, lv=lv_txt, mp=level.mp, res=label(self.active)),
                can_pay(self.active, level.mp))

    def _spell_menu_items(self) -> list[tuple[str, bool]]:
        return [self._spell_label(sp, self.spell_levels.get(sp, 1), mx) for sp, mx in self.spell_options]

    def _key_spell_menu(self, key) -> None:
        if key in (pygame.K_UP, pygame.K_DOWN):
            self._step_menu(key, [ok for _, ok in self._spell_menu_items()])
        elif key in (pygame.K_LEFT, pygame.K_RIGHT):
            spell_id, max_lv = self.spell_options[self.menu_index]
            step = -1 if key == pygame.K_LEFT else 1
            self.spell_levels[spell_id] = (self.spell_levels.get(spell_id, 1) - 1 + step) % max_lv + 1
            SFX.play("cursor")
        elif key in CONFIRM:
            spell_id, _ = self.spell_options[self.menu_index]
            lv = self.spell_levels.get(spell_id, 1)
            if not self._spell_label(spell_id, lv)[1]:
                return
            spell = self.catalog.get_spell(spell_id)
            level = spell.level(lv)
            self.spell_choice = (spell_id, lv)
            if spell.kind == "revive":
                from core.combat.revive import revive_range
                bodies = self.battle.revivable(self.active)
                if not bodies:
                    self._log([tr('Nenhum aliado caido ao alcance.')])
                    return
                self.spell_cells = set(cells_in_range(self.map, self.active.pos, 1, revive_range(self.active.character)))
                self.cursor = bodies[0].pos
                self.mode = Mode.SPELL_TARGET
                return
            from core.combat.techniques import spell_range
            lo, hi = spell_range(self.active, spell, level)
            self.spell_cells = set(cells_in_range(self.map, self.active.pos, lo, hi))
            self.cursor = self._default_spell_cursor(spell_id)
            self.mode = Mode.SPELL_TARGET
        elif key in CANCEL:
            self._back_to_menu("magic")

    def _default_spell_cursor(self, spell_id: str) -> Pos:
        spell = self.catalog.get_spell(spell_id)
        candidates = spell_affected_units(self.active, spell.target, self.spell_cells, self.living())
        if spell.target == "ally":
            candidates.sort(key=lambda u: u.character.hp / max(1, u.character.stats.max_hp))
        if candidates:
            return candidates[0].pos
        return self.active.pos if self.active.pos in self.spell_cells else next(iter(self.spell_cells))

    # ---- SPELL TARGET ----
    def _spell_targets_at_cursor(self) -> list[BattleUnit]:
        spell_id, lv = self.spell_choice
        spell = self.catalog.get_spell(spell_id)
        if spell.kind == "revive":
            return [u for u in self.battle.revivable(self.active) if u.pos == self.cursor]
        from core.combat.targeting import cap_targets
        area = spell_area(self.map, self.cursor, spell.level(lv))
        return cap_targets(spell_affected_units(self.active, spell.target, area, self.living()), self.cursor,
                           spell.level(lv).targets)

    def _key_spell_target(self, key) -> None:
        if key in DIRS:
            self._move_cursor(key, self.spell_cells)
        elif key in CONFIRM:
            spell_id, lv = self.spell_choice
            targets = self._spell_targets_at_cursor()
            if not targets:
                self._log([tr('Nenhum alvo valido na area.')])
                return
            if self.catalog.get_spell(spell_id).kind == "revive":
                caster = self.active
                outcome = self.battle.cast(spell_id, lv, self.cursor)
                self._show_spell(caster, outcome)
                self._play(self._support_scene(caster, outcome), self._end_turn)
                return
            if self.catalog.get_spell(spell_id).kind == "heal" and all(
                    t.character.hp >= t.character.stats.max_hp for t in targets):
                self._log([tr('Ninguem na area precisa de cura.')])
                return
            caster = self.active
            outcome = self.battle.cast(spell_id, lv, self.cursor)
            self._show_spell(caster, outcome)
            self._play(BattleCutscene.from_spell(self._screen_size(), self.hud, self.sprites, self.map,
                                                 outcome, caster) or self._support_scene(caster, outcome), self._end_turn)
        elif key in CANCEL:
            self.cursor = self.active.pos
            self.mode = Mode.SPELL_MENU

    # ---- ITEM MENU / TARGET ----
    def _item_useful(self, item_id: str, target: BattleUnit) -> bool:
        item = self.catalog.get_consumable(item_id)
        ch = target.character
        if item.kind == "heal_hp":
            return ch.hp < ch.stats.max_hp
        if item.kind == "heal_mp":
            return ch.mp < ch.stats.max_mp
        if item.kind == "heal_all":
            return ch.hp < ch.stats.max_hp or ch.mp < ch.stats.max_mp
        return True

    def _key_item_menu(self, key) -> None:
        items = self.active.character.items
        if key in (pygame.K_UP, pygame.K_DOWN):
            self.menu_index = (self.menu_index + (-1 if key == pygame.K_UP else 1)) % len(items)
        elif key in CONFIRM:
            self.item_slot = self.menu_index
            item_id = items[self.item_slot]
            if self.catalog.get_consumable(item_id).kind == "revive":
                self.targets = self.battle.item_bodies(self.active)
                if not self.targets:
                    self._log([tr('Nenhum aliado caido colado em voce.')])
                    return
            else:
                self.targets = item_targets(self.active, self.living())
            useful = [i for i, t in enumerate(self.targets) if self._item_useful(item_id, t)]
            self.target_index = useful[0] if useful else 0
            self.cursor = self.targets[self.target_index].pos
            self.mode = Mode.ITEM_TARGET
        elif key in CANCEL:
            self._back_to_menu("item")

    def _key_item_target(self, key) -> None:
        if key in DIRS:
            step = -1 if key in (pygame.K_UP, pygame.K_LEFT) else 1
            self.target_index = (self.target_index + step) % len(self.targets)
            self.cursor = self.targets[self.target_index].pos
        elif key in CONFIRM:
            target = self.targets[self.target_index]
            item_id = self.active.character.items[self.item_slot]
            if not self._item_useful(item_id, target):
                self._log([tr('{name} nao precisa disso agora.', name=target.name)])
                return
            user = self.active
            outcome = self.battle.use_item(self.item_slot, target)
            self._show_item(user, outcome)
            if outcome.kind == "revive":                 # Pena da Fenix: tela lateral da ressurreicao
                self._play(self._phoenix_scene(user, outcome), self._end_turn)
                return
            if self._level_up_sfx:
                self._level_up_sfx = False
                SFX.play("level_up")
            self._end_turn()
        elif key in CANCEL:
            self.cursor = self.active.pos
            self.menu_index = self.item_slot
            self.mode = Mode.ITEM_MENU

    def _reset_selection(self) -> None:
        self.move_range = None
        self.targets = []
        self.spell_choice = None
        self.spell_cells = set()
        self.ai_plan = None
        self.walking = []

    # ================= mensagens =================
    def _log(self, lines: list[str]) -> None:
        self.log_lines = lines[-8:]
        self.log_timer = LOG_SECONDS_BASE + LOG_SECONDS_PER_LINE * len(self.log_lines)

    def _popup(self, unit: BattleUnit, text: str, color) -> None:
        world = (unit.pos[0] * self.tile + self.tile // 2, unit.pos[1] * self.tile + self.tile // 2)
        self.popups.append(Popup(world, text, color))
        if color in (COLORS["bad"], COLORS["crit"]):
            self.hurt[unit] = HURT_SECONDS

    def _level_lines(self, outcome) -> list[str]:
        return [t for t, _ in self._level_lines_colored(outcome)]

    def _level_lines_colored(self, outcome) -> list[tuple[str, tuple]]:
        from presentation.result_box import LEVEL_COLOR
        lines = []
        for unit, xp in outcome.xp.items():
            if unit.team == "ally" and unit.is_alive:
                lines.append((tr('{name} ganhou {xp} XP.', name=unit.name, xp=xp), COLORS["text"]))
        for unit, ups in outcome.level_ups.items():
            if ups and unit.team == "ally":
                self._level_up_sfx = True
            for r in ups:
                lines.append((tr('{name} subiu para o Nv {new_level}!  {summary}', name=unit.name, new_level=r.new_level, summary=r.summary()), LEVEL_COLOR))
        return lines

    def _stage_results(self, outcome, defeated) -> list[str]:
        """Prepara o resultado que fica na tela lateral (derrotados, ouro e itens, XP, nivel) e devolve as linhas
        de espolio/XP para o registro. Espera confirmacao se alguem caiu, subiu de nivel ou houve espolio."""
        from presentation.result_box import DEFEAT_COLOR
        res = [(tr('{name} foi derrotado!', name=u.name), DEFEAT_COLOR) for u in defeated]
        loot = self._loot_lines()
        res += [(l, COLORS["good"]) for l in loot]
        level = self._level_lines_colored(outcome)
        res += level
        hold = bool(defeated or loot or any(ups for u, ups in outcome.level_ups.items() if u.team == "ally"))
        self._pending_results = (res, hold)
        return loot + [t for t, _ in level]

    def _show_attack(self, attacker: BattleUnit, outcome: AttackOutcome, target: BattleUnit) -> list[str]:
        if outcome.hesitated:
            SFX.play("hesitate")
            self._popup(target, "!", COLORS["crit"])
            lines = [tr('{name} hesitou diante de {name2}!', name=attacker.name, name2=target.name)]
            self._log(lines)
            return lines
        lines = [tr('{name} ataca das sombras! (critico ampliado)', name=attacker.name)] if outcome.revealed else []
        if outcome.focus:
            lines.append(tr('{name} esta em Foco Total: esquiva e contra-ataca!', name=target.name))
        for s in outcome.strikes:
            prefix = (tr('Contra-ataque! ') if s.is_counter else "") + (tr('Ataque duplo! ') if s.is_double else "")
            if not s.hit:
                lines.append(tr('{prefix}{name} errou!', prefix=prefix, name=s.attacker.name))
                self._popup(s.defender, tr('Errou'), COLORS["muted"])
                continue
            crit = tr('Critico! ') if s.crit else ""
            lines.append(tr('{prefix}{crit}{name} causa {damage} de dano em {name2}.', prefix=prefix, crit=crit, name=s.attacker.name, damage=s.damage, name2=s.defender.name))
            self._popup(s.defender, str(s.damage), COLORS["crit"] if s.crit else COLORS["bad"])
            if s.reflected:
                lines.append(tr('O escudo de {name} devolve {damage} de dano a {name2}!', name=s.defender.name, damage=s.reflected, name2=s.attacker.name))
                self._popup(s.attacker, str(s.reflected), COLORS["bad"])
            if s.killed:
                lines.append(tr('{name} foi derrotado!', name=s.defender.name))
        lines += self._stage_results(outcome, [s.defender for s in outcome.strikes if s.killed])
        self._log(lines)
        return lines

    def _loot_lines(self) -> list[str]:
        names = self.battle.last_loot
        lines = [tr('+{gold} de ouro', gold=self.battle.last_gold)] if getattr(self.battle, "last_gold", 0) else []
        return lines + ([tr('Encontrou: {join}', join=', '.join(names))] if names else [])

    def _map_vfx(self, outcome: SpellOutcome) -> None:
        """Efeito pequeno no mapa sobre cada alvo (cura e ressurreicao so aparecem aqui)."""
        kind = vfx.SPELL_VFX.get(outcome.spell_id)
        if not kind or outcome.style == "strike":
            return
        if kind == "drain":
            kind = "drain_hit"          # no mapa: so o redemoinho no alvo (a versao longa e da tela lateral)
        for e in outcome.effects:
            self.map_effects.append([e.target.pos, kind, 0.0])

    def _show_spell(self, caster: BattleUnit, outcome: SpellOutcome) -> list[str]:
        self._map_vfx(outcome)
        lines = [tr('{name} usa {spell_name} {spell_level}!  (-{mp_spent} {res})', name=caster.name, spell_name=outcome.spell_name, spell_level=outcome.spell_level, mp_spent=outcome.mp_spent, res=outcome.resource)]
        quiet = self.settings.animations          # com a tela lateral, o som sai na propria cena
        if outcome.kind == "buff" and not quiet:
            SFX.play(SPELL_SOUND.get(outcome.spell_id, "cast"))
        if outcome.kind in ("heal", "revive") and not quiet:
            SFX.play("level_up" if outcome.kind == "revive" else SPELL_SOUND.get(outcome.spell_id, "heal"))
        for e in outcome.effects:
            if outcome.kind == "revive":
                lines.append(tr('{name} volta a lutar com {amount} HP!', name=e.target.name, amount=e.amount))
                self._popup(e.target, f"+{e.amount}", COLORS["good"])
            elif outcome.kind == "buff" and self.catalog.get_spell(outcome.spell_id).buff_stat == "stealth":
                lv = self.catalog.get_spell(outcome.spell_id).level(outcome.spell_level)
                lines.append(tr('{name} some na fumaca! Inimigos nao conseguem mira-la ({turns} turnos).', name=e.target.name, turns=lv.turns))
                lines.append(tr('+{mov} de movimento e +{amount}% de critico ate atacar.', mov=lv.mov, amount=e.amount))
                self._popup(e.target, tr("FURTIVA"), COLORS["good"])
            elif outcome.kind == "buff" and self.catalog.get_spell(outcome.spell_id).buff_stat == "reflect":
                turns = self.catalog.get_spell(outcome.spell_id).level(outcome.spell_level).turns
                lines.append(tr('{name} ergue o escudo: devolve {amount}% do dano de golpes fisicos por {turns} turnos.', name=e.target.name, amount=e.amount, turns=turns))
                self._popup(e.target, tr("REFLETE"), COLORS["good"])
            elif outcome.kind == "buff" and self.catalog.get_spell(outcome.spell_id).buff_stat == "flight":
                lines.append(tr('{name} levanta voo! Golpes do chao erram mais; arcos e bestas acertam melhor.', name=e.target.name))
                self._popup(e.target, tr("NO AR"), COLORS["good"])
            elif outcome.kind == "buff" and self.catalog.get_spell(outcome.spell_id).buff_stat == "focus":
                turns = self.catalog.get_spell(outcome.spell_id).level(outcome.spell_level).turns
                lines.append(tr('{name} entra em Foco Total: esquiva e contra-ataca o proximo golpe fisico ({turns} turnos).', name=e.target.name, turns=turns))
                self._popup(e.target, tr("FOCO"), COLORS["good"])
            elif outcome.kind == "buff":
                spell = self.catalog.get_spell(outcome.spell_id)
                stat, level = spell.buff_stat, spell.level(outcome.spell_level)
                lines.append(tr('{name} ganha +{amount}% de {get} por {turns} turnos!', name=e.target.name, amount=e.amount, get=BUFF_NAME.get(stat, stat), turns=level.turns))
                for extra_stat, pct in spell.extra_buffs:
                    lines.append(tr('{name}: {pct:+d}% de {get}.', name=e.target.name, pct=pct, get=BUFF_NAME.get(extra_stat, extra_stat)))
                if level.mov:
                    lines.append(tr('{name}: +{mov} de movimento.', name=e.target.name, mov=level.mov))
                self._popup(e.target, f"+{e.amount}% {BUFF_SHORT.get(stat, stat)}", COLORS["good"])
            elif outcome.kind == "heal":
                lines.append(tr('{name} recupera {amount} HP.', name=e.target.name, amount=e.amount))
                self._popup(e.target, f"+{e.amount}", COLORS["good"])
            elif e.dodged:
                lines.append(tr('{name} esquiva em Foco Total!', name=e.target.name))
                self._popup(e.target, tr('Esquivou'), COLORS["muted"])
            else:
                if len(e.strikes) > 1:
                    hits = " + ".join(tr('{damage} (critico)', damage=d) if c else str(d) for d, c, _ in e.strikes)
                    lines.append(tr('{n} golpes em {name}: {hits}.', n=len(e.strikes), name=e.target.name, hits=hits))
                if e.crit:
                    lines.append(tr('Critico! {name} sofre {amount} de dano.', name=e.target.name, amount=e.amount))
                else:
                    lines.append(tr('{name} sofre {amount} de dano.', name=e.target.name, amount=e.amount))
                self._popup(e.target, str(e.amount), COLORS["crit"] if e.crit else COLORS["bad"])
                if e.reflected:
                    lines.append(tr('O escudo de {name} devolve {damage} de dano a {name2}!', name=e.target.name, damage=e.reflected, name2=caster.name))
                    self._popup(caster, str(e.reflected), COLORS["bad"])
                if e.killed:
                    lines.append(tr('{name} foi derrotado!', name=e.target.name))
                elif e.stun:
                    lines.append(tr('{name} fica atordoado por {turns} turno(s)!', name=e.target.name, turns=e.stun))
                    self._popup(e.target, tr("ATORDOADO"), COLORS["muted"])
                if e.bleed and not e.killed:
                    lines.append(tr('{name} sangra: perde {bleed} HP por turno ({turns} turnos).', name=e.target.name, bleed=e.bleed,
                                    turns=self.catalog.get_spell(outcome.spell_id).bleed_turns))
                    self._popup(e.target, tr("SANGRANDO"), COLORS["bad"])
        lines += self._flush_battle_events()
        if outcome.drained:
            lines.append(tr('{name} drena {drained} HP!', name=caster.name, drained=outcome.drained))
            self._popup(caster, f"+{outcome.drained}", COLORS["good"])
        lines += self._stage_results(outcome, [e.target for e in outcome.effects if e.killed])
        self._log(lines)
        return lines

    def _show_item(self, user: BattleUnit, outcome: ItemOutcome) -> None:
        t = outcome.target
        item = next((c for c in self.catalog.consumables.values() if c.name == outcome.item_name), None)
        turns = item.turns if item else 3
        stats = ", ".join(BUFF_NAME.get(s, s) for s in (item.buffs if item else ()))
        effect = {"heal_hp": tr('recupera {amount} HP', amount=outcome.amount), "heal_mp": tr('recupera {amount} MP', amount=outcome.amount),
                  "heal_all": tr('recupera {amount} HP e todo o MP', amount=outcome.amount),
                  "boost": tr('ganha +{amount} de {attribute}', amount=outcome.amount, attribute=outcome.attribute),
                  "buff": tr('ganha +{amount}% de {stats} por {turns} turnos', amount=outcome.amount, stats=stats, turns=turns),
                  "cure": tr('fica imune a veneno e sangramento por {turns} turnos', turns=turns),
                  "ward": tr('fica protegido do terreno (brejo, lava) por {turns} turnos', turns=turns),
                  "revive": tr('volta a lutar com {amount} HP!', amount=outcome.amount)}.get(outcome.kind, "")
        color = COLORS["mp"] if outcome.kind == "heal_mp" else COLORS["good"]
        if not (outcome.kind == "revive" and self.settings.animations):     # a Fenix toca o som na tela lateral
            SFX.play({"boost": "cast", "buff": "cast", "revive": "level_up"}.get(outcome.kind, "heal"))
        popup = {"buff": f"+{outcome.amount}%", "cure": tr("IMUNE"), "ward": tr("PROTEGIDO")}.get(outcome.kind, f"+{outcome.amount}")
        self._popup(t, popup, color)
        if outcome.kind == "revive":
            self._log([tr('{name} usa {item_name}.', name=user.name, item_name=outcome.item_name), f"{t.name} {effect}."]
                      + self._stage_results(outcome, []))
            return
        self._log([tr('{name} usa {item_name}.', name=user.name, item_name=outcome.item_name), f"{t.name} {effect}."] + self._level_lines(outcome))

    def _debug_give_xp(self) -> None:
        unit = self.unit_at(self.cursor)
        if not unit:
            return
        results = gain_xp(unit.character, XP_PER_LEVEL, self.rng)
        if results:
            r = results[-1]
            self._log([tr('{name} subiu para o Nv {new_level}!  {summary}', name=unit.name, new_level=r.new_level, summary=r.summary())])
        else:
            self._log([tr('{name} ja esta no nivel maximo.', name=unit.name)])
        if unit is self.active:
            self.move_range = self.battle.move_range()

    def _debug_promote(self) -> None:
        unit = self.unit_at(self.cursor)
        if not unit:
            return
        ch = unit.character
        if can_promote(ch):
            old = ch.char_class.name
            promote(ch, self.catalog)
            self._log([tr('{name} foi promovido: {old} -> {name2}!', name=unit.name, old=old, name2=ch.char_class.name)])
            if unit is self.active:
                self.move_range = self.battle.move_range()
        elif ch.char_class.promotes_to:
            self._log([tr('{name} precisa do Nv {promotion_level} para promover.', name=unit.name, promotion_level=ch.char_class.promotion_level)])
        else:
            self._log([tr('{name} nao possui promocao.', name=ch.char_class.name)])

    # ================= atualizacao =================
    MAP_VFX_TIME = 0.8

    def update(self, dt: float) -> None:
        self.clock += dt
        self.update_events()
        for fx in self.map_effects:
            fx[2] += dt
        self.map_effects = [fx for fx in self.map_effects if fx[2] < self.MAP_VFX_TIME]
        if self.mode == Mode.CUTSCENE:   # mapa "congelado" enquanto a tela lateral roda
            if self.result_box is not None and self.result_shown:
                self.result_box.update(dt)           # cena parada no fim; espera Z (ou fecha sozinha)
                finished = self.result_box.done
            else:
                self.cutscene.update(dt)
                if self.result_box is not None and self.cutscene.t >= self._results_at():
                    self.result_shown = True
                    finished = False
                else:
                    finished = self.cutscene.done
            if finished:
                self.cutscene, self.result_box, self.result_shown = None, None, False
                then, self._after_cutscene = self._after_cutscene, None
                then()
            return
        if self.mode == Mode.INTRO:
            self.timer -= dt
            if self.timer <= 0:
                self._begin_turn(self.battle.start())
            return

        if self.log_timer > 0:
            self.log_timer -= dt
            if self.log_timer <= 0:
                self.log_lines = []
        for u in list(self.hurt):
            self.hurt[u] -= dt
            if self.hurt[u] <= 0:
                del self.hurt[u]
        for p in self.popups:
            p.timer -= dt
        self.popups = [p for p in self.popups if p.timer > 0]
        self._follow(self.cursor)

        if self.mode in (Mode.WALKING, Mode.ENEMY_WALK):
            self._update_walk(dt)
        elif self.mode == Mode.ENEMY_THINK:
            self.timer -= dt
            if self.timer <= 0:
                self.ai_plan = self.battle.plan_ai_turn()
                self.walking = self.ai_plan.path[1:]
                self.walk_timer = 0.0
                self.mode = Mode.ENEMY_WALK
        elif self.mode == Mode.ENEMY_RESULT:
            self.timer -= dt
            if self.timer <= 0:
                self._end_turn()

    def _update_walk(self, dt: float) -> None:
        self.walk_timer += dt
        while self.walking and self.walk_timer >= MOVE_STEP_SECONDS:
            self.walk_timer -= MOVE_STEP_SECONDS
            self.active.pos = self.walking.pop(0)
            self.cursor = self.active.pos
        if self.walking:
            return
        if self.mode == Mode.WALKING:
            self._open_action_menu()
        else:
            self._finish_enemy_action()

    def _finish_enemy_action(self) -> None:
        plan = self.ai_plan
        attacker = self.active
        outcome = self.battle.execute_ai_action(plan)
        cutscene = None
        if hasattr(outcome, "combo"):                      # a IA trocou a acao por um ataque sincrono
            from presentation.sync_scene import SyncScene
            lines = self._show_sync(outcome)
            cutscene = SyncScene(self._screen_size(), self.sprites, self.map, outcome)
        elif isinstance(outcome, AttackOutcome):
            lines = self._show_attack(attacker, outcome, plan.target)
            cutscene = BattleCutscene.from_attack(self._screen_size(), self.hud, self.sprites, self.map,
                                                  outcome, attacker, plan.target)
        elif isinstance(outcome, SpellOutcome):
            lines = self._show_spell(attacker, outcome)
            cutscene = BattleCutscene.from_spell(self._screen_size(), self.hud, self.sprites, self.map,
                                                 outcome, attacker) or self._support_scene(attacker, outcome)
        else:
            lines = []

        def after() -> None:
            self.mode = Mode.ENEMY_RESULT
            self.timer = ENEMY_RESULT_BASE + ENEMY_RESULT_PER_LINE * len(lines) if lines else 0.15
        self._play(cutscene, after)

    # ================= desenho =================
    def _prerender_map(self) -> pygame.Surface:
        from presentation import map_paint
        if map_paint.enabled(self.defn.map_path):
            try:
                return map_paint.paint(self.tmx, self.defn.map_path)
            except Exception as exc:                     # nunca trava a batalha por causa do visual
                print(f"[map_paint] {self.defn.map_path}: {exc}; usando tiles")
        surf = pygame.Surface((self.map.width * self.tile, self.map.height * self.tile))
        for layer in self.tmx.visible_layers:
            if hasattr(layer, "tiles"):
                for x, y, image in layer.tiles():
                    if image is not None:        # gid fora do tileset (ex.: tileset sendo regenerado)
                        surf.blit(image, (x * self.tile, y * self.tile))
        return surf

    def _rect(self, pos: Pos) -> pygame.Rect:
        return pygame.Rect((pos[0] - self.camera[0]) * self.tile, (pos[1] - self.camera[1]) * self.tile,
                           self.tile, self.tile)

    MOVE_FILL = (77, 102)      # alcance de movimento: preenchimento ~35% (30%..40%), pulsando devagar
    MOVE_EDGE = (140, 205)     # borda 55%..80%, acompanhando o pulso
    MOVE_PULSE_HZ = 0.8

    def _overlay(self, screen: pygame.Surface, cells, rgba, soft: bool = False) -> None:
        tint = pygame.Surface((self.tile, self.tile), pygame.SRCALPHA)
        if soft:                       # area de movimento: quase transparente, pulsando suave
            k = 0.5 + 0.5 * math.sin(self.clock * 2 * math.pi * self.MOVE_PULSE_HZ)
            fill = round(self.MOVE_FILL[0] + (self.MOVE_FILL[1] - self.MOVE_FILL[0]) * k)
            edge = round(self.MOVE_EDGE[0] + (self.MOVE_EDGE[1] - self.MOVE_EDGE[0]) * k)
            tint.fill((*rgba[:3], fill))
            pygame.draw.rect(tint, (*rgba[:3], edge), tint.get_rect(), 1)
            for pos in cells:
                screen.blit(tint, self._rect(pos))
            return
        tint.fill(rgba)
        for pos in cells:
            screen.blit(tint, self._rect(pos))
            pygame.draw.rect(screen, rgba[:3], self._rect(pos), 1)

    @property
    def fx_ready(self) -> bool:
        """Pode ser desenhada em camadas (chao com efeitos de luz + resto por cima)? A tela lateral nao."""
        return self.mode != Mode.CUTSCENE

    def draw(self, screen: pygame.Surface) -> None:
        if self.mode == Mode.CUTSCENE:
            self.cutscene.draw(screen)
            if self.result_box is not None and self.result_shown:
                self.result_box.draw(screen)
            return
        self.draw_world(screen)
        self.draw_ui(screen)

    def draw_world(self, screen: pygame.Surface) -> None:
        """Camada do chao (recebe os efeitos de luz): so o mapa pintado, na posicao da camera."""
        screen.fill((0, 0, 0))
        view = pygame.Rect(self.camera[0] * self.tile, self.camera[1] * self.tile, *self.view_px)
        screen.blit(self.map_surface, (0, 0), view)

    def draw_ui(self, screen: pygame.Surface) -> None:
        """Tudo por cima do chao, sem efeito: alcance, unidades, cursor, numeros, painel e menus."""
        screen.set_clip(pygame.Rect(0, 0, *self.view_px))
        self._draw_overlays(screen)
        occupied = {u.pos for u in self.living()}
        for body in self.battle.bodies("ally"):        # aliados caidos: no chao, com o prazo para ressuscitar
            if body.pos not in occupied:
                self._draw_body(screen, body)
        for unit in sorted(self.living(), key=lambda u: u.pos[1]):
            self._draw_unit(screen, unit)
        if self.active and self.mode not in (Mode.GAME_OVER, Mode.INTRO):
            pygame.draw.rect(screen, COLORS["path"], self._rect(self.active.pos).inflate(2, 2), 2)
        for pos, kind, age in self.map_effects:            # efeitos de magia sobre os alvos no mapa
            idx = min(vfx.N - 1, int(age / self.MAP_VFX_TIME * vfx.N))
            img = vfx.frame(kind, idx, scale=1)
            r = self._rect(pos)
            screen.blit(img, img.get_rect(midbottom=(r.centerx, r.bottom + 2)))
        pygame.draw.rect(screen, COLORS["cursor"], self._rect(self.cursor).inflate(-2, -2), 2)
        self.hud.popups(screen, self.popups, (self.camera[0] * self.tile, self.camera[1] * self.tile))
        screen.set_clip(None)
        self._draw_scroll_hints(screen)
        self._draw_mode_widgets(screen)
        self.hud.combat_log(screen, self.log_lines)
        focused = self.focused_unit()
        self.hud.panel(screen, self.map.terrain_at(self.cursor), focused, HELP.get(self.mode, tr("Turno inimigo...")),
                       affinity=bool(focused and affinity_active(focused, self.map)))
        self.hud.turn_strip(screen, self.battle.round, self.active, self.battle.upcoming(7),
                            self.defn.objective.describe())
        if self.show_sheet and self.focused_unit():
            self.hud.sheet(screen, self.focused_unit(), self.catalog, self.sprites)
        if self.mode == Mode.INTRO:
            self.hud.title_card(screen, self.defn.name, [self.defn.intro, tr('Objetivo: {describe}', describe=self.defn.objective.describe()),
                                                          "", tr('Z para comecar')])
        elif self.mode == Mode.GAME_OVER:
            won = self.battle.status() == VICTORY
            self.hud.banner(screen, tr('VITORIA!') if won else tr('DERROTA...'), won,
                            hint=tr('Z: continuar') if won else (tr('Z: recuar') if self.defn.encounter else tr('Z: tentar de novo')),
                            subtitle=self._reward_text() if won else self.defn.objective.describe())

    def _reward_text(self) -> str:
        gold = self.defn.reward_gold + self.battle.loot_gold
        items = len(self.battle.loot)
        return tr('Recompensa: {gold} ouro', gold=gold) + (tr('  +  {items} item(ns) encontrado(s)', items=items) if items else "")

    def _draw_scroll_hints(self, screen) -> None:
        """Setinhas nas bordas quando ha mapa alem da tela."""
        w, h = self.view_px
        cx, cy = self.camera
        arrows = []
        if cx > 0:
            arrows.append([(4, h // 2), (12, h // 2 - 8), (12, h // 2 + 8)])
        if cx + self.view_w < self.map.width:
            arrows.append([(w - 4, h // 2), (w - 12, h // 2 - 8), (w - 12, h // 2 + 8)])
        if cy > 0:
            arrows.append([(w // 2, 4), (w // 2 - 8, 12), (w // 2 + 8, 12)])
        if cy + self.view_h < self.map.height:
            arrows.append([(w // 2, h - 4), (w // 2 - 8, h - 12), (w // 2 + 8, h - 12)])
        for pts in arrows:
            pygame.draw.polygon(screen, COLORS["cursor"], pts)

    def _draw_overlays(self, screen) -> None:
        if self.mode == Mode.PLAYER_MOVE:
            self._overlay(screen, self.move_range.destinations, COLORS["move"], soft=True)
            if self.move_range.can_reach(self.cursor):
                path = self.move_range.path_to(self.cursor)
                if len(path) > 1:
                    pygame.draw.lines(screen, COLORS["path"], False,
                                      [self._rect(p).center for p in path], 4)
            hovered = self.unit_at(self.cursor)
            if hovered and hovered.is_enemy_of(self.active):
                self._overlay(screen, self.battle.move_range(hovered).destinations, COLORS["enemy_move"], soft=True)
        elif self.mode == Mode.ENEMY_THINK:            # turno da IA: inimigo em vermelho, marionete do grupo em azul
            color = COLORS["move"] if self.active and self.active.team == "ally" else COLORS["enemy_move"]
            self._overlay(screen, self.battle.move_range().destinations, color, soft=True)
        elif self.mode in (Mode.ACTION_MENU, Mode.ATTACK_TARGET):
            lo, hi = weapon_range(self.active)
            self._overlay(screen, cells_in_range(self.map, self.active.pos, lo, hi), COLORS["attack"])
        elif self.mode == Mode.ITEM_TARGET:
            self._overlay(screen, [t.pos for t in self.targets], COLORS["move"])
        elif self.mode == Mode.SYNC_TARGET:
            self._overlay(screen, [t.pos for t in self.targets], COLORS["attack"])
            self._overlay(screen, [self.sync_partner.pos], COLORS["move"])
        elif self.mode == Mode.SPELL_TARGET:
            spell_id, lv = self.spell_choice
            self._overlay(screen, self.spell_cells, COLORS["spell_range"])
            area = spell_area(self.map, self.cursor, self.catalog.get_spell(spell_id).level(lv))
            self._overlay(screen, area, COLORS["spell_area"])

    def _draw_mode_widgets(self, screen) -> None:
        anchor = self._rect(self.active.pos).center if self.active else (0, 0)
        if self.mode == Mode.ACTION_MENU:
            items = [(label, ok) for label, ok, _ in self.menu_items]
            self.hud.menu(screen, self.active.name, items, self.menu_index, anchor)
        elif self.mode == Mode.ATTACK_TARGET:
            target = self.targets[self.target_index]
            fc = attack_forecast(self.active, target, self.map, self.living())
            self.hud.attack_forecast(screen, self.active, target, fc)
        elif self.mode == Mode.SPELL_MENU:
            items = self._spell_menu_items()
            self.hud.menu(screen, self._magic_label(self.active), items, self.menu_index, anchor)
        elif self.mode == Mode.SPELL_TARGET:
            self._draw_spell_preview(screen)
        elif self.mode == Mode.ITEM_MENU:
            items = [(self.catalog.get_consumable(i).name, True) for i in self.active.character.items]
            self.hud.menu(screen, tr('Item'), items, self.menu_index, anchor)
        elif self.mode == Mode.ITEM_TARGET:
            self._draw_item_preview(screen)
        elif self.mode == Mode.SYNC_PARTNER:
            items = [(f"{p.name}: {c.name}", True) for p, c in self.sync_choices]
            self.hud.menu(screen, tr('Parceiro'), items, self.menu_index, anchor)
        elif self.mode == Mode.SYNC_TARGET:
            self._draw_sync_preview(screen)

    def _draw_item_preview(self, screen) -> None:
        item = self.catalog.get_consumable(self.active.character.items[self.item_slot])
        t = self.targets[self.target_index]
        ch = t.character
        if item.kind == "heal_hp":
            value, color = tr('+{min} HP  (HP {hp}/{max_hp})', min=min(item.power, ch.stats.max_hp - ch.hp), hp=ch.hp, max_hp=ch.stats.max_hp), COLORS["good"]
        elif item.kind == "heal_mp":
            value, color = tr('+{min} MP  (MP {mp}/{max_mp})', min=min(item.power, ch.stats.max_mp - ch.mp), mp=ch.mp, max_mp=ch.stats.max_mp), COLORS["mp"]
        elif item.kind == "heal_all":
            value, color = tr('HP e MP totais  (HP {hp}/{max_hp})', hp=ch.hp, max_hp=ch.stats.max_hp), COLORS["good"]
        elif item.kind == "buff":
            value, color = tr('+{power}% {join} ({turns} turnos)', power=item.power, join=', '.join(BUFF_SHORT.get(s, s) for s in item.buffs), turns=item.turns), COLORS["good"]
        elif item.kind == "cure":
            value, color = tr('imune a veneno/sangramento ({turns} turnos)', turns=item.turns), COLORS["good"]
        elif item.kind == "ward":
            value, color = tr('protegido do terreno ({turns} turnos)', turns=item.turns), COLORS["good"]
        elif item.kind == "revive":
            value, color = tr('volta com {power}% do HP', power=item.power), COLORS["good"]
        else:
            value, color = tr('+{power} {attribute} (permanente)', power=item.power, attribute=item.attribute), COLORS["good"]
        self.hud.spell_preview(screen, item.name, [(t.name, value, color)])

    def _draw_spell_preview(self, screen) -> None:
        spell_id, lv = self.spell_choice
        spell = self.catalog.get_spell(spell_id)
        level = spell.level(lv)
        lines = []
        targets = self._spell_targets_at_cursor()
        for t in targets:
            if spell.kind == "buff" and spell.buff_stat == "stealth":
                lines.append((t.name, tr('Furtiva {turns} turnos: +{mov} MOV, +{power}% CRIT', turns=level.turns, mov=level.mov, power=level.power), COLORS["good"]))
                continue
            if spell.kind == "buff" and spell.buff_stat == "reflect":
                lines.append((t.name, tr('Devolve {power}% do dano fisico recebido ({turns} turnos)', power=level.power, turns=level.turns), COLORS["good"]))
                continue
            if spell.kind == "buff" and spell.buff_stat == "flight":
                lines.append((t.name, tr('No ar: -15 de acerto para golpes do chao'), COLORS["good"]))
                continue
            if spell.kind == "buff" and spell.buff_stat == "focus":
                lines.append((t.name, tr('Esquiva e contra-ataca o proximo golpe fisico ({turns} turnos)', turns=level.turns), COLORS["good"]))
                continue
            if spell.kind == "buff":
                text = tr('+{power}% {get} ({turns} turnos)', power=level.power, get=BUFF_NAME.get(spell.buff_stat, spell.buff_stat), turns=level.turns)
                for extra_stat, pct in spell.extra_buffs:
                    text += f"  {pct:+d}% {BUFF_SHORT.get(extra_stat, extra_stat)}"
                if level.mov:
                    text += f"  +{level.mov} MOV"
                lines.append((t.name, text, COLORS["good"]))
                continue
            if spell.kind == "heal":
                missing = t.character.stats.max_hp - t.character.hp
                lines.append((t.name, tr('+{min} HP', min=min(missing, spell_heal(self.active, level))), COLORS["good"]))
            else:
                dmg = spell_damage(self.active, t, level, self.map, spell_id, spell)
                from core.combat.weapon_fx import holy_bonus
                from core.combat.techniques import stun_turns
                extra = tr('  SOMBRIO +50%') if holy_bonus(spell_id, t) > 1 else ""
                if spell.split and len(targets) > 1:        # forca dividida entre os alvos
                    dmg = max(1, round(dmg / len(targets)))
                    extra += tr('  dividido por {n}', n=len(targets))
                if spell.crit_pct:
                    extra += tr('  CRITICO!')
                if spell.hits > 1:
                    extra += tr('  x{hits} golpes', hits=spell.hits)
                if spell.crit_chance:
                    extra += tr('  crit {pct}%', pct=spell.crit_chance)
                if stun_turns(spell, t):
                    extra += (tr('  atordoa {turns} se critico', turns=stun_turns(spell, t)) if spell.stun_on_crit
                              else tr('  atordoa {turns}', turns=stun_turns(spell, t)))
                lines.append((t.name, tr('~{dmg} dano (HP {hp}){extra}', dmg=dmg, hp=t.character.hp, extra=extra), COLORS["bad"]))
        if spell.drain_pct:
            lines.append((tr('Dreno {drain_pct}%', drain_pct=spell.drain_pct), tr('dano -> HP'), COLORS["good"]))
        from core.combat.skill_points import label
        self.hud.spell_preview(screen, tr('{name} {lv}  ({mp} {res})', name=spell.name, lv=lv, mp=level.mp, res=label(self.active)), lines)

    def _draw_body(self, screen: pygame.Surface, unit: BattleUnit) -> None:
        r = self._rect(unit.pos)
        cls_id = self.sprites.id_for(unit.character)
        if self.sprites.has_poses(cls_id):
            img = self.sprites.pose(cls_id, unit.team, POSE_DEFEATED)
            img = pygame.transform.scale(img, (r.w, r.w * img.get_height() // img.get_width()))
        else:
            img = self.sprites.frame(cls_id, unit.team, 0).copy()
        img = img.copy()
        img.set_alpha(200)
        screen.blit(img, img.get_rect(midbottom=(r.centerx, r.bottom - 1)))
        left = self.battle.rounds_left(unit)
        badge = pygame.Rect(r.right - 13, r.y + 1, 12, 12)
        pygame.draw.rect(screen, (150, 30, 40), badge, border_radius=3)
        t = self.hud.small.render(str(left), True, (255, 255, 255))
        screen.blit(t, t.get_rect(center=badge.center))

    def _draw_unit(self, screen: pygame.Surface, unit: BattleUnit) -> None:
        r = self._rect(unit.pos)
        speed = 4 if unit is self.active else 2
        frame = int(self.clock * speed + (unit.pos[0] * 0.37)) % 2
        cls_id, face_left = self.sprites.id_for(unit.character), unit.team != "ally"
        shake = 0
        if unit in self.hurt and self.sprites.has_poses(cls_id):
            img = self.sprites.pose(cls_id, unit.team, POSE_HURT, face_left)
            shake = 2 if int(self.hurt[unit] * 30) % 2 else -2
        else:
            img = self.sprites.frame(cls_id, unit.team, frame, face_left=face_left)
        from core.combat.flight import airborne
        lift = 0
        if airborne(unit):                                 # no ar: flutua acima de uma sombra menor
            lift = max(2, self.tile // 6) + int(2 * math.sin(self.clock * 3 + unit.pos[0]))
            shadow = pygame.Surface((self.tile * 2 // 3, self.tile // 5), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 70), shadow.get_rect())
            screen.blit(shadow, shadow.get_rect(center=(r.centerx + 2, r.bottom - 4)))
        elif self._unit_shadow is not None:                # sombra no chao (mapas pintados)
            screen.blit(self._unit_shadow, self._unit_shadow.get_rect(center=(r.centerx + 2, r.bottom - 4)))
        if stealth.is_hidden(unit):                        # na fumaca: translucida
            img = img.copy()
            img.set_alpha(105 + int(25 * math.sin(self.clock * 3)))
        from core.combat.puppet import is_puppet
        if is_puppet(unit):                                # marionete do Pacto dos Ossos: aura roxa pulsando
            glow = pygame.Surface((self.tile, self.tile // 2), pygame.SRCALPHA)
            a = 90 + int(50 * math.sin(self.clock * 4))
            pygame.draw.ellipse(glow, (150, 60, 210, a), glow.get_rect())
            screen.blit(glow, glow.get_rect(center=(r.centerx, r.bottom - 5)))
        screen.blit(img, img.get_rect(midbottom=(r.centerx + shake, r.bottom - 1 - lift)))
        ch = unit.character
        self.hud.bar(screen, pygame.Rect(r.x + 4, r.bottom - 3, r.w - 8, 3),
                     ch.hp / max(1, ch.stats.max_hp), COLORS["hp"])
