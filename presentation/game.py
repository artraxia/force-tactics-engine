"""Controlador do jogo: titulo -> batalhas da campanha -> fim, com save/load.

Saves (pasta saves/):
  slot1.json      campanha (gravada ao iniciar um jogo novo e a cada vitoria)
  quicksave.json  batalha em andamento (F5 no turno de um aliado; F9 carrega)
  <nome>.json / <nome>_quicksave.json  saves alternativos (python main.py --slot <nome>, ex.: testes)
  settings.json   preferencias (escala da janela)

Escala: o jogo desenha numa tela logica de 640x604 e amplia com vizinho-mais-proximo, para a pixel art ficar
nitida. F11 alterna 1x, 1.5x, 2x, 3x (so as que cabem no monitor) e depois tela cheia; a janela tambem pode ser
redimensionada. Em qualquer tamanho a imagem mantem a proporcao, centralizada com faixas pretas.
"""
from __future__ import annotations

from core.i18n import tr

import json
import random
from functools import partial
from pathlib import Path

import pygame

from core.characters import GameCatalog
from core.events import (
    CampaignState, WorldMap, add_new_heroes, prepare_enemies, rename_heroes, complete_battle, definition_from_raw,
    leave_encounter, load_battle, load_battle_definition, load_campaign, new_campaign, save_battle, save_campaign,
    setup_battle,
)
from core.events import encounter as enc
from core.terrain import TerrainRegistry, load_battle_map
from core.turns import VICTORY
from presentation.battle_scene import BattleScene, Mode, Settings
from presentation.sprites import SpriteBank
from presentation.title_scene import TitleScene
from presentation.party_select import PartySelectScene
from presentation.sfx import SFX
from presentation.text import Canvas
from presentation.town_scene import TownScene
from presentation.world_scene import WorldMapScene

FPS = 60
UI_MOVE = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)
UI_OK = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE)
UI_BACK = (pygame.K_x, pygame.K_ESCAPE)
SUGGESTED_PARTY = 6   # sugestao de tamanho do grupo na primeira batalha
SCALES = (1, 1.5, 2, 3)   # 1.5 para monitores onde 2x nao cabe (ex.: MacBook 1710x1107)
DEFAULT_SCALE = 2




def boss_of(battle) -> tuple[str, str] | None:
    """(classe, nome) do chefe derrotado nesta batalha, se for uma luta de chefe com cena propria."""
    from presentation.boss_scene import BOSS_FX
    if battle is None:
        return None
    for u in battle.units:
        if u.team == "enemy" and u.character.char_class.id in BOSS_FX:
            return u.character.char_class.id, u.character.char_class.name
    return None

def load_campaign_first(data_dir) -> str:
    """Primeira fase da campanha (data/campaign.json)."""
    import json
    from pathlib import Path
    return json.loads((Path(data_dir) / "campaign.json").read_text())["first_battle"]

class Music:
    """Trilha chiptune (assets/music/*.wav) com pygame.mixer; M liga/desliga."""

    def __init__(self, folder: Path, enabled: bool = True):
        self.folder = folder
        self.enabled = enabled
        self.current: str | None = None
        self._looping = False
        self._started: bool | None = None
        self._offset = 0.0
        self._positions: dict[str, float] = {}
        self._lengths: dict[str, float] = {}
        try:
            pygame.mixer.init()
            self.ok = True
        except pygame.error:
            self.ok = False

    STYLE = "_16"   # versao 16 bits (FM celta); cai para a 8 bits se o arquivo nao existir

    def _path(self, name: str) -> Path | None:
        for cand in (f"{name}{self.STYLE}.ogg", f"{name}{self.STYLE}.wav", f"{name}.ogg", f"{name}.wav"):
            if (self.folder / cand).exists():
                return self.folder / cand
        return None

    def _length(self, name: str) -> float:
        if name not in self._lengths:
            try:
                self._lengths[name] = pygame.mixer.Sound(str(self._path(name))).get_length()
            except (pygame.error, TypeError):
                self._lengths[name] = 0.0
        return self._lengths[name]

    def play(self, name: str, resume: bool = False, fade_ms: int = 0) -> None:
        """Toca em loop. resume=True: volta do ponto onde a faixa parou (marcha <-> confronto na batalha)."""
        if not self.ok or name == self.current:
            return
        path = self._path(name)
        if path is None:
            return
        if self.current and self._looping and self._started is not None:   # guarda onde a faixa atual estava
            length = self._length(self.current)
            if length:
                self._positions[self.current] = (self._offset + pygame.mixer.music.get_pos() / 1000) % length
        if not resume:
            self._positions.clear()
        self.current, self._looping = name, True
        self._offset = self._positions.get(name, 0.0) if resume else 0.0
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.set_volume(0.5)
        self._started = None
        if self.enabled:
            try:
                pygame.mixer.music.play(-1, start=self._offset, fade_ms=fade_ms)
            except pygame.error:                       # formato sem busca: comeca do inicio
                self._offset = 0.0
                pygame.mixer.music.play(-1, fade_ms=fade_ms)
            self._started = True

    def play_once(self, name: str) -> None:
        """Jingle sem loop (vitoria). Depois de tocar, fica em silencio ate a proxima cena."""
        if not self.ok or name == self.current:
            return
        path = self._path(name)
        if path is None:
            return
        self.current, self._looping, self._started = name, False, None
        self._positions.clear()
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.set_volume(0.55)
        if self.enabled:
            pygame.mixer.music.play(0)

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        if not self.ok:
            return self.enabled
        if self.enabled:
            if self.current:
                pygame.mixer.music.play(-1)
        else:
            pygame.mixer.music.stop()
        return self.enabled


class Game:
    def __init__(self, root: Path, screen: pygame.Surface | None = None, canvas_size: tuple[int, int] = (640, 604),
                 slot: str = "slot1", start_in_town: bool = False):
        """`screen` dado (testes): desenha direto nele, sem escala. Sem `screen`: cria a janela com a escala salva."""
        self.root = root
        self.data = root / "data"
        self.saves = root / "saves"
        self.slot = self.saves / f"{slot}.json"
        self.quick = self.saves / ("quicksave.json" if slot == "slot1" else f"{slot}_quicksave.json")
        self.prefs_file = self.saves / "settings.json"
        self.prefs = self._load_prefs()
        self.gl = None                 # GLPresenter (efeitos de luz) quando a janela e OpenGL
        self._gl_broken = False        # falhou nesta sessao: fica na janela comum ate fechar o jogo
        self._fx_world = None          # mapa-mundi do quadro atual (desenhado em camadas para o shader)
        self._overlay: pygame.Surface | None = None
        self.light_fx = bool(self.prefs.get("light_fx", True))
        if screen is not None:
            self.screen = self.window = screen
            self.scale = 1
            self.fullscreen = False
        else:
            self.screen = Canvas(canvas_size)          # anota os textos para redesenha-los nitidos
            self.screen.hires = bool(self.prefs.get("crisp_text", True))
            self.ui = Canvas(canvas_size, pygame.SRCALPHA)   # interface por cima do mapa com efeitos de luz
            self.ui.hires = self.screen.hires
            self.fullscreen = bool(self.prefs.get("fullscreen", False))
            self.scale = self._fit_scale(self.prefs.get("scale", DEFAULT_SCALE))
            self.window = self._open_window()
        self.catalog = GameCatalog.from_dir(self.data)
        self.registry = TerrainRegistry.from_json(self.data / "terrains.json")
        self.sprites = SpriteBank(root / "assets/sprites")
        self.settings = Settings()
        self.music = Music(root / "assets/music", enabled=self.prefs.get("music", True))
        SFX.setup(root / "assets/sfx", enabled=self.prefs.get("sfx", True))
        self.state: CampaignState | None = None
        self.worlds = self._load_worlds()
        self.world: WorldMap | None = None
        self._terrain_cache: dict = {}
        self.in_camp = False          # cidade aberta como acampamento (parada de batalha sem cidade)
        self.scene = self._title()
        if start_in_town and self.slot.exists():      # atalho de teste: carrega o save e entra na cidade
            self._handle_request("continue")
            if not self.state.finished:
                self.in_camp = False
                self.scene = self._town()

    # ---------- janela / escala ----------
    def _load_prefs(self) -> dict:
        try:
            return json.loads(self.prefs_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_prefs(self) -> None:
        self.saves.mkdir(parents=True, exist_ok=True)
        self.prefs_file.write_text(json.dumps(self.prefs, indent=1), encoding="utf-8")

    def _fit_scale(self, scale: float) -> float:
        """Maior escala <= pedida que cabe no monitor (com folga para a barra de titulo)."""
        info = pygame.display.Info()
        w, h = self.screen.get_size()
        if info.current_w <= 0 or info.current_h <= 0:        # driver sem monitor (testes): sem limite
            return max(1, min(scale, SCALES[-1]))
        fits = [s for s in SCALES if s * w <= info.current_w and s * h <= info.current_h - 60] or [1]
        return max([s for s in fits if s <= scale] or [fits[0]])

    def scale_label(self) -> str:
        return tr('tela cheia') if self.fullscreen else f"{self.scale:g}x"

    def _open_window(self) -> pygame.Surface:
        if self.gl is not None:
            self.gl.release()
            self.gl = None
        w, h = self.screen.get_size()
        size, flags = ((0, 0), pygame.FULLSCREEN) if self.fullscreen else \
            ((int(w * self.scale), int(h * self.scale)), pygame.RESIZABLE)
        if self.light_fx and not self._gl_broken:
            try:                                          # efeitos de luz: janela OpenGL + GLPresenter
                from presentation.gl_display import GLPresenter, set_gl_attributes
                set_gl_attributes()
                window = pygame.display.set_mode(size, flags | pygame.OPENGL | pygame.DOUBLEBUF)
                self.gl = GLPresenter()
                return window
            except Exception as exc:                      # sem OpenGL 3.3 / moderngl: janela comum
                self._gl_off(exc)
        return pygame.display.set_mode(size, flags)

    def _gl_off(self, exc: BaseException) -> None:
        import sys
        print(f"[efeitos de luz] desligados nesta sessao: {exc!r}", file=sys.stderr)
        self._gl_broken = True
        if self.gl is not None:
            self.gl.release()
        self.gl = None

    def _window_size(self) -> tuple[int, int]:
        return pygame.display.get_window_size() if self.gl is not None else self.window.get_size()

    def set_scale(self, scale: float) -> None:
        self.fullscreen = False
        self.scale = self._fit_scale(scale)
        self.prefs["scale"] = self.scale
        self.prefs["fullscreen"] = False
        self._save_prefs()
        if self.window is not self.screen:
            self.window = self._open_window()

    def set_fullscreen(self, on: bool) -> None:
        self.fullscreen = on
        self.prefs["fullscreen"] = on
        self._save_prefs()
        if self.window is not self.screen:
            self.window = self._open_window()

    def cycle_display(self) -> None:
        """F11: proxima escala que cabe no monitor; depois da maior, tela cheia; depois volta a 1x."""
        if self.fullscreen:
            self.set_scale(1)
            return
        bigger = [s for s in SCALES if s > self.scale and self._fit_scale(s) == s]
        if bigger:
            self.set_scale(bigger[0])
        else:
            self.set_fullscreen(True)

    def view_rect(self) -> pygame.Rect:
        """Onde a tela logica aparece na janela: maior tamanho com a mesma proporcao, centralizado."""
        ww, wh = self._window_size()
        w, h = self.screen.get_size()
        k = min(ww / w, wh / h)
        rect = pygame.Rect(0, 0, max(1, round(w * k)), max(1, round(h * k)))
        rect.center = (ww // 2, wh // 2)
        return rect

    def _present(self, dt: float = 0.0) -> None:
        if self.gl is not None:
            try:
                self._present_gl(dt)
                pygame.display.flip()
                return
            except Exception as exc:                      # qualquer erro: volta para a janela comum
                self._gl_off(exc)
                self.window = self._open_window()
                if self._fx_world is not None:            # o quadro foi desenhado em camadas: junta as duas
                    self.screen.blit(self.ui, (0, 0))
                    self._fx_world = None
        if self.window is self.screen:
            pass
        else:
            rect = self.view_rect()
            if rect.size == self.window.get_size() == self.screen.get_size():
                self.window.blit(self.screen, (0, 0))
            else:
                if rect.size != self.window.get_size():
                    self.window.fill((0, 0, 0))                 # faixas pretas
                self.window.blit(pygame.transform.scale(self.screen, rect.size), rect)   # vizinho mais proximo
            if isinstance(self.screen, Canvas):
                self.screen.draw_hires(self.window, rect)       # textos na resolucao real da janela
        pygame.display.flip()

    def _present_gl(self, dt: float) -> None:
        size = self._window_size()
        rect = self.view_rect()
        if self._overlay is None or self._overlay.get_size() != size:
            self._overlay = pygame.Surface(size, pygame.SRCALPHA)
        over = self._overlay
        scene = self._fx_world
        if scene is not None:                             # mapa-mundi: so a interface vai por cima do shader
            over.fill((0, 0, 0, 0))
            over.blit(pygame.transform.scale(self.ui, rect.size), rect)   # sobre transparente: copia exata
            self.ui.draw_hires(over, rect)
            world = self._fx_params(scene, rect)
            self.gl.present(size, over, world, dt)
        else:                                             # outras telas: quadro pronto, so copiado
            over.fill((0, 0, 0, 255))
            over.blit(pygame.transform.scale(self.screen, rect.size), rect)
            self.screen.draw_hires(over, rect)
            self.gl.present(size, over, None, dt)

    def _chapter_of(self, world) -> int:
        return next((i + 1 for i, w in enumerate(self.worlds) if w is world), 1)

    def _fx_params(self, scene, rect: pygame.Rect) -> dict:
        """Parametros do shader para o mapa-mundi ou para o chao de uma batalha."""
        from presentation.gl_display import BATTLE_DUSK, DUSK_BY_CHAPTER, SPELL_LIGHT, TOWN_LIGHT
        if isinstance(scene, WorldMapScene):
            from presentation.world_scene import MAP_H, TILE
            terrain = scene.terrain
            mw, mh = terrain.width * TILE, terrain.height * TILE
            px, py = scene.leader_px()
            col, rad, day = TOWN_LIGHT
            lights = [(((s.pos[0] + 0.5) / terrain.width, (s.pos[1] + 0.5) / terrain.height), col, rad, day)
                      for _, s in scene.revealed() if s.is_town]
            return {"frame": self.screen, "key": scene.world.map_path, "terrain": terrain, "view": tuple(rect),
                    "region": (1.0, MAP_H / self.screen.get_height()), "torch": (px / mw, (py - 14) / mh),
                    "lights": lights, "dusk": DUSK_BY_CHAPTER.get(self._chapter_of(scene.world), 0.3)}
        # batalha: camera em casas, luzes das magias no chao enquanto acontecem
        from presentation import backdrops, vfx
        vw, vh = scene.view_w, scene.view_h
        cx, cy = scene.camera

        def at(pos):
            return ((pos[0] - cx + 0.5) / vw, (pos[1] - cy + 0.5) / vh)
        lights = []
        for pos, kind, age in scene.map_effects:
            col = SPELL_LIGHT.get(kind)
            if col:
                fade = max(0.0, 1.0 - age / scene.MAP_VFX_TIME)
                lights.append((at(pos), tuple(c * fade * 1.4 for c in col), 0.22, 0.7))
        active = scene.active
        chapter = backdrops.chapter(scene.defn.scale_as or scene.defn.id)
        lw, lh = scene.view_px
        return {"frame": self.screen, "key": scene.defn.map_path, "terrain": scene.map, "view": tuple(rect),
                "region": (lw / self.screen.get_width(), lh / self.screen.get_height()),
                "cam": (float(cx), float(cy)), "view_tiles": (float(vw), float(vh)),
                "torch": at(active.pos) if active is not None else None, "lights": lights[:8],
                "dusk": DUSK_BY_CHAPTER.get(chapter, 0.3) * BATTLE_DUSK, "vignette": 0.3}

    def set_light_fx(self, on: bool) -> None:
        self.light_fx = on
        self.prefs["light_fx"] = on
        self._save_prefs()
        self._gl_broken = False
        if self.window is not self.screen:
            self.window = self._open_window()

    # ---------- cenas ----------
    def _defn(self, battle_id: str):
        return load_battle_definition(self.data, battle_id)

    def _load_worlds(self) -> list[WorldMap]:
        """Um mapa-mundi por capitulo (data/world/chapter*.json, em ordem)."""
        worlds = []
        for path in sorted((self.data / "world").glob("chapter*.json"), key=lambda p: int(p.stem[7:] or 0)):
            try:
                worlds.append(WorldMap.load(path, self.root))
            except (OSError, ValueError, KeyError):
                pass
        return worlds

    def _world_for(self, battle_id: str | None) -> WorldMap | None:
        """Capitulo cuja rota contem a batalha."""
        return next((w for w in self.worlds if battle_id and w.battle_index(battle_id) is not None), None)

    def _world(self, rewards: list[str] | None = None, message: str = ""):
        """Mapa-mundi do capitulo da batalha atual; fora da rota (outros capitulos) cai na cidade/batalha direto."""
        self.world = self._world_for(self.state.battle_id)
        if self.world is None:
            return self._town(rewards) if self.state.completed else self._start_battle()
        if self.world.map_path not in self._terrain_cache:
            self._terrain_cache[self.world.map_path] = load_battle_map(self.world.map_path, self.registry)
        ids = {s.battle_id for s in self.world.stops}
        defs = {k: self._defn(k) for k in ids}
        scene = WorldMapScene(self.world, self.state, self.sprites, self.screen.get_size(),
                              {k: d.name for k, d in defs.items()}, {k: d.intro for k, d in defs.items()},
                              self._terrain_cache[self.world.map_path], rewards=rewards,
                              encounters=self.prefs.get("random_encounters", True), catalog=self.catalog)
        if message:
            scene.notify(message)
        return scene

    def _start_encounter(self) -> BattleScene:
        defn = definition_from_raw(self.state.encounter, self.data)
        battle = setup_battle(defn, self.state, self.catalog, self.registry, random.Random())
        return BattleScene(battle, defn, self.sprites, self.settings)

    def _retreat(self, message: str, to_safety: bool):
        """Fim de um encontro sem vitoria: grupo recomposto. Fuga fica onde estava; derrota volta a ultima cidade
        (ou parada) segura."""
        leave_encounter(self.state)
        safe = self.state.safe_pos
        if to_safety and safe and self._world_for(self.state.battle_id) and safe.get("world") == self._world_for(self.state.battle_id).name:
            self.state.world_pos = dict(safe)
        save_campaign(self.slot, self.state)
        self.quick.unlink(missing_ok=True)
        return self._world(message=message)

    def _title(self, message: str = "") -> TitleScene:
        label, ngplus = None, 0
        if self.slot.exists():
            try:
                saved = load_campaign(self.slot, self.catalog)
                label = tr('campanha concluida') if saved.finished else self._defn(saved.battle_id).name
                if saved.cycle and not saved.finished:
                    label = tr('NG+{cycle}  {label}', cycle=saved.cycle, label=label)
                if saved.finished:
                    ngplus = saved.cycle + 1
            except (ValueError, KeyError, OSError):
                label = None
        crisp = self.prefs.get("crisp_text", True) if isinstance(self.screen, Canvas) else None
        light = self.light_fx if isinstance(self.screen, Canvas) else None
        return TitleScene(self.screen.get_size(), label, message,
                          variation=self.prefs.get("enemy_variation", True), ngplus=ngplus, crisp_text=crisp,
                          light_fx=light)

    def _start_battle(self) -> BattleScene:
        defn = self._defn(self.state.battle_id)
        had_roll = defn.id in self.state.enemy_rolls
        varied = prepare_enemies(self.state, defn, self.data, self.catalog, random.Random(),
                                 self.prefs.get("enemy_variation", True))
        if varied != had_roll:           # sorteio novo (ou desligado): grava, para repetir igual apos derrota
            save_campaign(self.slot, self.state)
        battle = setup_battle(defn, self.state, self.catalog, self.registry, random.Random())
        return BattleScene(battle, defn, self.sprites, self.settings)

    def _select(self, can_cancel: bool, before_battle: bool = False) -> PartySelectScene:
        defn = self._defn(self.state.battle_id)
        slots = len(defn.start_positions)
        return PartySelectScene(self.state, self.catalog, self.sprites, self.screen.get_size(), slots,
                                min(slots, SUGGESTED_PARTY), defn.name, can_cancel or before_battle, before_battle)

    def _town(self, rewards: list[str] | None = None, town_battle: str | None = None):
        """Cidade (a loja e a da fase `town_battle`, a que vem depois dela na rota); sem grupo ainda (inicio do
        jogo) vai para a selecao."""
        if not self.state.party:
            return self._select(can_cancel=False)
        current = self._defn(self.state.battle_id)
        defn = self._defn(town_battle) if town_battle and town_battle != current.id else current
        return TownScene(self.state, defn, self.catalog, self.sprites, self.screen.get_size(), rewards,
                         camp=self.in_camp, next_name=current.name)

    def _restart(self) -> None:
        """Reabre o jogo do zero (troca de idioma: todos os textos sao carregados de novo no idioma escolhido)."""
        import os
        import sys
        if self.window is self.screen:          # testes: sem janela propria, so recarrega o idioma
            from core.i18n import set_language
            set_language(self.prefs["language"])
            self.scene = self._title()
            return
        pygame.quit()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    # ---------- pedidos das cenas ----------
    def _handle_request(self, request: str) -> None:
        scene = self.scene
        if request == "quit":
            raise SystemExit
        if request == "toggle_language":
            from core.i18n import LANGUAGES, language
            codes = list(LANGUAGES)
            self.prefs["language"] = codes[(codes.index(language()) + 1) % len(codes)]
            self._save_prefs()
            self._restart()
            return
        if request == "toggle_light_fx":
            self.set_light_fx(not self.light_fx)
            index = scene.index
            msg = tr('Efeitos de luz: ') + (tr('ligado') if self.light_fx else tr('desligado'))
            if self.light_fx and self.gl is None:
                msg = tr('Efeitos de luz indisponiveis nesta placa de video.')
            self.scene = self._title(msg)
            self.scene.index = index
            return
        if request == "toggle_crisp_text":
            on = not self.prefs.get("crisp_text", True)
            self.prefs["crisp_text"] = on
            self._save_prefs()
            if isinstance(self.screen, Canvas):
                self.screen.begin_frame()
                self.screen.hires = on
                self.ui.begin_frame()
                self.ui.hires = on
            index = scene.index
            self.scene = self._title(tr('Texto nitido: ') + (tr('ligado') if on else tr('desligado')))
            self.scene.index = index
            return
        if request == "toggle_variation":
            self.prefs["enemy_variation"] = not self.prefs.get("enemy_variation", True)
            self._save_prefs()
            index = scene.index
            self.scene = self._title(tr('Inimigos variaveis: ') + (tr('ligado') if self.prefs["enemy_variation"] else
                                     tr('desligado (fases sempre iguais)')))
            self.scene.index = index
            return
        if request == "new":
            self.state = new_campaign(self.data, self.catalog, random.Random())
            save_campaign(self.slot, self.state)
            self.quick.unlink(missing_ok=True)
            self.scene = self._select(can_cancel=False)
        elif request == "party_ok" and getattr(scene, "before_battle", False):
            save_campaign(self.slot, self.state)          # escolheu quem luta: comeca a batalha
            self.scene = self._start_battle()
        elif request == "party_cancel" and getattr(scene, "before_battle", False):
            self.scene = self._world()
        elif request == "party_ok":
            save_campaign(self.slot, self.state)
            self.scene = self._town() if isinstance(self.scene, PartySelectScene) and self.scene.can_cancel \
                else self._world()
        elif request == "party_cancel":
            self.scene = self._town()
        elif request == "formation":
            self.scene = self._select(can_cancel=True)
        elif request == "ngplus":
            from core.events.ngplus import start_new_game_plus
            self.state = load_campaign(self.slot, self.catalog)
            add_new_heroes(self.state, self.data, self.catalog)
            start_new_game_plus(self.state, load_campaign_first(self.data))
            save_campaign(self.slot, self.state)
            self.quick.unlink(missing_ok=True)
            self.scene = self._world()
            if hasattr(self.scene, "notify"):
                self.scene.notify(tr('Novo Jogo+ {cycle}: os inimigos agora acompanham o nivel do seu grupo!', cycle=self.state.cycle))
        elif request == "continue":
            self.state = load_campaign(self.slot, self.catalog)
            renamed = rename_heroes(self.state, self.data)
            added = add_new_heroes(self.state, self.data, self.catalog)
            if added or renamed:
                save_campaign(self.slot, self.state)
            if self.state.finished:
                self.scene = self._title(tr('Campanha concluida! Escolha Novo Jogo+ ou Novo jogo.'))
            elif self.state.encounter:          # fechou o jogo no meio de um encontro: a luta recomeca
                self.scene = self._start_encounter()
            else:
                self.scene = self._world()
            if added and hasattr(self.scene, "notify"):
                self.scene.notify(tr('Novo heroi na reserva: {join} (Quartel > Formacao)', join=', '.join(added)))
        elif request == "next" and boss_of(scene.battle) and not getattr(self, "_boss_shown", False):
            # chefe derrotado: motion comic do chefe antes de seguir (depois volta para este mesmo "next")
            from presentation.anime_scene import AnimeVictoryScene, has_anime
            from presentation.boss_scene import BOSS_FX, FALL_TEXT
            cls_id, name = boss_of(scene.battle)
            self._boss_shown = True
            if has_anime(cls_id):
                self._after_boss = scene
                self.scene = AnimeVictoryScene(self.screen.get_size(), cls_id, name, FALL_TEXT[BOSS_FX[cls_id]])
            else:
                self._handle_request("next")
        elif request == "boss_done":
            scene, self.scene = self._after_boss, self._after_boss
            self._handle_request("next")
        elif request == "next":
            self._boss_shown = False
            rewards = complete_battle(self.state, scene.defn, scene.battle)
            save_campaign(self.slot, self.state)
            self.quick.unlink(missing_ok=True)
            if self.state.finished:
                self.scene = self._title(tr('Parabens! O dragao caiu! Novo Jogo+ liberado: recomece com seu grupo.'))
            else:
                self.scene = self._world(rewards=rewards)
        elif request == "flee":
            self.scene = self._retreat(tr('O grupo fugiu da batalha!'), to_safety=False)
        elif request == "retry" and getattr(scene, "defn", None) is not None and scene.defn.encounter:
            self.scene = self._retreat(tr('Derrota... o grupo recuou para um lugar seguro.'), to_safety=True)
        elif request == "depart":
            save_campaign(self.slot, self.state)
            self.scene = self._world()
        elif request == "enter_town":
            stop = scene.place_here()
            self.in_camp = False
            self.state.safe_pos = dict(self.state.world_pos or {})
            save_campaign(self.slot, self.state)
            self.scene = self._town(town_battle=stop.battle_id if stop else None)
        elif request == "enter_battle":                # batalha da rota: primeiro escolhe quem vai lutar
            self.state.safe_pos = dict(self.state.world_pos or {})
            save_campaign(self.slot, self.state)
            self.scene = self._select(can_cancel=True, before_battle=True)
        elif request == "chest":
            chest = scene.chest_here()
            classes = {c.char_class.id for c in self.state.everyone}
            ref = enc.roll_chest(self.catalog, enc.chapter_of(self.state.battle_id), classes, random.Random(),
                                 self.state.cycle, self.data)
            name = ref.name(self.catalog)
            if self.state.inventory.add(ref):
                self.state.chests.append(chest["id"])
                save_campaign(self.slot, self.state)
                tier = getattr(self.catalog.get_weapon(ref.id) if ref.kind == "weapon" else
                               self.catalog.get_accessory(ref.id) if ref.kind == "accessory" else None, "tier", 0)
                tag = tr('  (EPICO!)') if tier >= 5 else tr('  (lendario!)') if tier == 4 else ""
                SFX.play("level_up" if tier >= 4 else "confirm")
                scene.rewards = [tr('Bau aberto: {name}{tag}', name=name, tag=tag)]
            else:
                scene.notify(tr('Inventario cheio: venda ou guarde algo antes de abrir o bau.'))
        elif request == "encounter":
            self.state.encounter = enc.generate(self.data, self.catalog, self.state.battle_id, random.Random(),
                                                danger=scene.danger, leader=self.state.leader or None)
            save_campaign(self.slot, self.state)
            self.scene = self._start_encounter()
        elif request == "toggle_encounters":
            on = not self.prefs.get("random_encounters", True)
            self.prefs["random_encounters"] = on
            self._save_prefs()
            scene.encounters = on
            scene.notify(tr('Encontros aleatorios ') + (tr('ligados') if on else tr('desligados (so as batalhas da rota)')))
        elif request == "camp":
            self.in_camp = True
            save_campaign(self.slot, self.state)
            self.scene = self._town()
        elif request == "save":
            save_campaign(self.slot, self.state)
            scene.notify(tr('Jogo salvo.'))
        elif request == "retry":
            self.state = load_campaign(self.slot, self.catalog)   # volta ao inicio da batalha
            self.scene = self._start_battle()
        elif request == "quicksave":
            save_battle(self.quick, self.state, scene.battle)
            scene.notify(tr('Jogo salvo (F9 para carregar).'))
        elif request == "quickload":
            if not self.quick.exists():
                scene.notify(tr('Nenhum jogo salvo nesta batalha (F5 salva).'))
                return
            self.state, defn, battle = load_battle(self.quick, partial(load_battle_definition, self.data),
                                                   self.catalog, self.registry)
            self.scene = BattleScene(battle, defn, self.sprites, self.settings, resume=True)

    def _scene_music(self) -> None:
        scene = self.scene
        if isinstance(scene, BattleScene):
            if scene.mode == Mode.GAME_OVER and scene.battle.status() == VICTORY:
                self.music.play_once("victory")
            elif scene.mode == Mode.CUTSCENE:          # tela lateral de ataque: tema de confronto
                self.music.play("clash", resume=True, fade_ms=120)
            else:
                self.music.play("battle_march", resume=self.music.current == "clash", fade_ms=120)
        elif isinstance(scene, WorldMapScene):
            self.music.play("world_map")
        elif type(scene).__name__ in ("BossVictoryScene", "AnimeVictoryScene"):
            self.music.play_once("victory")
        elif isinstance(scene, (TownScene, PartySelectScene)):
            self.music.play("town_jig")
        else:
            self.music.play("title_theme")

    # ---------- laco principal ----------
    def run(self) -> None:
        clock = pygame.time.Clock()
        try:
            while True:
                dt = clock.tick(FPS) / 1000
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                        on = self.music.toggle()
                        self.prefs["music"] = on
                        self._save_prefs()
                        if hasattr(self.scene, "notify"):
                            self.scene.notify(tr('Musica ligada') if on else tr('Musica desligada'))
                        continue
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_n:
                        on = SFX.toggle()
                        self.prefs["sfx"] = on
                        self._save_prefs()
                        if hasattr(self.scene, "notify"):
                            self.scene.notify(tr('Efeitos ligados') if on else tr('Efeitos desligados'))
                        continue
                    if event.type == pygame.KEYDOWN and not isinstance(self.scene, WorldMapScene):
                        if event.key in UI_MOVE:
                            SFX.play("cursor")
                        elif event.key in UI_OK:
                            SFX.play("confirm")
                        elif event.key in UI_BACK:
                            SFX.play("cancel")
                    if event.type in (pygame.VIDEORESIZE, pygame.WINDOWSIZECHANGED) and self.window is not self.screen:
                        self.window = pygame.display.get_surface()      # janela redimensionada: reajusta a imagem
                        continue
                    if event.type == pygame.KEYDOWN and (event.key == pygame.K_F11 or (
                            event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT)):   # F11 ou Option+Enter
                        self.cycle_display()
                        pygame.display.set_caption(f"Force Tactics  ({self.scale_label()})")
                        continue
                    self.scene.handle_event(event)
                self._scene_music()
                self.scene.update(dt)
                if isinstance(self.screen, Canvas):
                    self.screen.begin_frame()
                if self.gl is not None and (isinstance(self.scene, WorldMapScene)
                                            or getattr(self.scene, "fx_ready", False)):
                    self._fx_world = self.scene               # mapa em camadas: mapa (com luz) + interface
                    self.scene.draw_world(self.screen)
                    self.ui.begin_frame()
                    self.ui.fill((0, 0, 0, 0))
                    self.scene.draw_ui(self.ui)
                else:
                    self._fx_world = None
                    self.scene.draw(self.screen)
                self._present(dt)
                if self.scene.request:
                    request, self.scene.request = self.scene.request, None
                    self._handle_request(request)
        except SystemExit:
            return
