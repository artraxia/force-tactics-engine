"""Prova de conceito: pos-processamento por shader (GPU, moderngl) no mapa-mundi.

O jogo continua desenhando o quadro com pygame-ce; o shader recebe esse quadro como textura e aplica:
  - agua: ondulacao (distorcao) + brilho especular que corre pela superficie;
  - lava: brilho emissivo pulsando + distorcao de calor;
  - luz do entardecer: tom quente/azulado conforme a hora, sombra de nuvens passando;
  - luzes: tocha em volta do lider e janelas acesas nas cidades;
  - vinheta e um bloom leve nas partes claras.
Uma mascara de terreno (agua / lava / mata), tirada do mapa do capitulo, diz onde cada efeito vale.

    python tools/shader_preview.py                # gera previews/shaders/ (antes/depois + video curto)
    python tools/shader_preview.py --live [N]     # janela ao vivo no capitulo N (setas andam; 1-4 hora do dia;
                                                  #   F11 ou Option+Enter: tela cheia; janela redimensionavel)
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import moderngl  # noqa: E402
import numpy as np  # noqa: E402
import pygame  # noqa: E402

W, H, MAP_H, TILE = 640, 604, 480, 32
WATER = {"shallow_water", "deep_water", "swamp_water"}
LAVA = {"lava"}
FOREST = {"forest", "dense_forest", "dead_forest", "palm_grove", "scorched_forest"}

VERT = """
#version 330
in vec2 pos;
out vec2 uv;
void main() { uv = pos * 0.5 + 0.5; gl_Position = vec4(pos, 0.0, 1.0); }
"""

FRAG = """
#version 330
uniform sampler2D frame;     // quadro do pygame
uniform sampler2D mask;      // R agua, G lava, B mata (uma casa por texel, filtro linear)
uniform sampler2D ui;        // textos, marcadores e painel (RGBA), por cima de tudo, sem efeito
uniform float t;
uniform float map_frac;      // fracao da altura ocupada pelo mapa (o painel embaixo fica intacto)
uniform vec2 grid;           // casas do mapa (20 x 15)
uniform vec2 leader;         // lider, em uv do mapa
uniform vec2 towns[8];
uniform int n_towns;
uniform float dusk;          // 0 dia ... 1 noite
in vec2 uv;
out vec4 color;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) { float v = 0.0, a = 0.5; for (int k = 0; k < 4; k++) { v += a * noise(p); p *= 2.1; a *= 0.5; } return v; }

void main() {
    vec2 st = vec2(uv.x, 1.0 - uv.y);                 // origem no topo, como o pygame
    vec4 u = texture(ui, st);
    if (st.y > map_frac) { color = vec4(mix(texture(frame, st).rgb, u.rgb, u.a), 1.0); return; }
    vec2 m = vec2(st.x, st.y / map_frac);              // uv dentro do mapa
    vec3 k = texture(mask, m).rgb;
    float water = smoothstep(0.25, 0.75, k.r), lava = smoothstep(0.25, 0.75, k.g), forest = k.b;

    // distorcao: ondas na agua, calor subindo na lava
    vec2 px = 1.0 / vec2(640.0, 604.0);
    vec2 wave = vec2(sin(m.y * 90.0 + t * 2.2) + sin((m.x + m.y) * 55.0 - t * 1.7),
                     cos(m.x * 80.0 - t * 1.9)) * 1.1 * px * water;
    vec2 heat = vec2(0.0, (fbm(m * 18.0 + vec2(0.0, -t * 1.4)) - 0.5) * 3.0) * px * lava;
    vec3 c = texture(frame, st + wave + heat).rgb;

    // brilho correndo pela agua
    float glint = pow(max(0.0, sin((m.x * 2.0 - m.y) * 60.0 + t * 3.0) * fbm(m * 40.0 + t * 0.3)), 6.0);
    c += water * glint * vec3(0.55, 0.65, 0.75);
    c = mix(c, c * vec3(0.92, 1.0, 1.08), water * 0.5);

    // lava: emissiva, pulsando
    float pulse = 0.6 + 0.4 * sin(t * 2.0 + fbm(m * 10.0) * 6.28);
    c += lava * pulse * vec3(0.55, 0.18, 0.02) * (0.6 + fbm(m * 25.0 - t * 0.5));

    // sombra das nuvens passando
    float cloud = smoothstep(0.55, 0.8, fbm(m * 3.0 + vec2(t * 0.025, t * 0.012)));
    c *= 1.0 - 0.22 * cloud * (1.0 - dusk);

    // iluminacao: luz ambiente (dia -> entardecer -> noite) + poças de luz quente
    vec3 day = vec3(1.0), sunset = vec3(1.0, 0.8, 0.62), night = vec3(0.30, 0.36, 0.58);
    vec3 ambient = dusk < 0.5 ? mix(day, sunset, dusk * 2.0) : mix(sunset, night, (dusk - 0.5) * 2.0);
    vec2 aspect = vec2(grid.x / grid.y, 1.0);
    float torch = smoothstep(0.20, 0.0, length((m - leader) * aspect)) * (0.85 + 0.15 * noise(vec2(t * 6.0)));
    float towns_l = 0.0;
    for (int i = 0; i < 8; i++) {
        if (i >= n_towns) break;
        towns_l += smoothstep(0.17, 0.0, length((m - towns[i]) * aspect)) * (0.9 + 0.1 * noise(vec2(t * 2.0, float(i))));
    }
    float spill = 0.0;                                      // lava ilumina o chao em volta
    for (int i = -3; i <= 3; i++) for (int j = -3; j <= 3; j++)
        spill += texture(mask, m + vec2(i, j) / grid * 0.9).g;
    spill = spill / 49.0 * (0.85 + 0.15 * sin(t * 2.0));
    vec3 warm = vec3(1.0, 0.62, 0.3);
    vec3 light = ambient + warm * (torch * 0.9 + towns_l * 0.8 + spill * 1.6) * dusk;
    c *= light;
    c += lava * vec3(0.35, 0.1, 0.0) * dusk;                // lava continua brilhando no escuro

    // bloom barato nas partes claras + vinheta
    vec3 blur = vec3(0.0);
    for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
        blur += texture(frame, st + vec2(i, j) * px * 2.5).rgb;
    blur /= 25.0;
    c += max(blur - 0.72, 0.0) * 0.6;
    vec2 v = m - 0.5;
    c *= 1.0 - smoothstep(0.4, 0.9, length(v * vec2(1.1, 1.3))) * 0.45;
    color = vec4(mix(clamp(c, 0.0, 1.0), u.rgb, u.a), 1.0);
}
"""


class ShaderPost:
    """Aplica o shader num quadro do pygame. `ctx` pode ser o contexto da janela (ao vivo) ou um offscreen."""

    def __init__(self, ctx: moderngl.Context, mask: np.ndarray, towns: list[tuple[float, float]]):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4")
        self.vao = ctx.vertex_array(self.prog, [(ctx.buffer(quad.tobytes()), "2f", "pos")])
        self.frame = ctx.texture((W, H), 3)
        self.frame.filter = (moderngl.NEAREST, moderngl.NEAREST)
        h, w, _ = mask.shape
        self.mask = ctx.texture((w, h), 3, (mask * 255).astype("u1").tobytes())
        self.mask.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.ui = ctx.texture((W, H), 4)
        self.ui.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.prog["frame"] = 0
        self.prog["mask"] = 1
        self.prog["ui"] = 2
        self.prog["map_frac"] = MAP_H / H
        self.prog["grid"] = (w, h)
        pad = towns[:8] + [(0.0, 0.0)] * (8 - len(towns[:8]))
        self.prog["towns"].write(np.array(pad, dtype="f4").tobytes())
        self.prog["n_towns"] = len(towns[:8])

    def render(self, surface: pygame.Surface, ui: pygame.Surface, t: float, leader: tuple[float, float],
               dusk: float) -> None:
        self.frame.write(pygame.image.tobytes(surface, "RGB"))
        self.ui.write(pygame.image.tobytes(ui, "RGBA"))
        self.frame.use(0)
        self.mask.use(1)
        self.ui.use(2)
        self.prog["t"] = t
        self.prog["leader"] = leader
        self.prog["dusk"] = dusk
        self.vao.render(moderngl.TRIANGLE_STRIP)


def draw_layers(scene, world: pygame.Surface, ui: pygame.Surface) -> None:
    """Mapa, baus, marcadores e lider na camada que recebe o shader; nomes e painel na camada de interface."""
    world.fill((12, 14, 24))
    world.blit(scene.map_surface, (0, 0))
    scene._draw_markers(world)
    scene._draw_chests(world)
    scene._draw_leader(world)
    ui.fill((0, 0, 0, 0))
    for surf, rect in scene._label_surfs:
        bg = pygame.Surface((rect.w + 6, rect.h + 2), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 150))
        ui.blit(bg, (rect.x - 3, rect.y - 1))
        ui.blit(surf, rect)
    scene._draw_panel(ui)


def terrain_mask(scene) -> np.ndarray:
    terrain = scene.terrain
    out = np.zeros((terrain.height, terrain.width, 3), dtype="f4")
    for y in range(terrain.height):
        for x in range(terrain.width):
            tid = terrain.terrain_at((x, y)).id
            out[y, x] = (tid in WATER, tid in LAVA, tid in FOREST)
    return out


def make_scene(chapter: int):
    """Mapa-mundi do capitulo num save de teste em memoria (nada e gravado em disco)."""
    from core.characters import GameCatalog
    from core.events import WorldMap, new_campaign
    from core.terrain import TerrainRegistry, load_battle_map
    from presentation.sprites import SpriteBank
    from presentation.world_scene import WorldMapScene
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:6]])
    world = WorldMap.load(data / f"world/chapter{chapter}.json", ROOT)
    state.battle_id = world.stops[-1].battle_id           # tudo revelado
    terrain = load_battle_map(world.map_path, TerrainRegistry.from_json(data / "terrains.json"))
    from core.events import load_battle_definition
    names = {s.battle_id: load_battle_definition(data, s.battle_id).name for s in world.stops}
    scene = WorldMapScene(world, state, SpriteBank(ROOT / "assets/sprites"), (W, H), names, {}, terrain,
                          encounters=False)
    return scene


def town_uvs(scene) -> list[tuple[float, float]]:
    tw, th = scene.terrain.width, scene.terrain.height
    return [((s.pos[0] + 0.5) / tw, (s.pos[1] + 0.5) / th) for s in scene.world.stops if s.is_town]


def leader_uv(scene) -> tuple[float, float]:
    px, py = scene.leader_px()
    return px / (scene.terrain.width * TILE), (py - 14) / (scene.terrain.height * TILE)


def render_previews() -> None:
    out = ROOT / "previews/shaders"
    out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    ctx = moderngl.create_standalone_context(require=330)
    fbo = ctx.simple_framebuffer((W, H), components=3)
    fbo.use()
    ffmpeg = Path.home() / ".local/bin/ffmpeg"
    for chapter, dusk in ((1, 0.45), (3, 0.7), (5, 0.75)):
        scene = make_scene(chapter)
        post = ShaderPost(ctx, terrain_mask(scene), town_uvs(scene))
        surf = pygame.Surface((W, H))
        ui = pygame.Surface((W, H), pygame.SRCALPHA)
        frames_dir = out / f"frames_c{chapter}"
        frames_dir.mkdir(exist_ok=True)
        n = 90                                           # 3 s a 30 fps
        t0 = time.perf_counter()
        for i in range(n):
            scene.update(1 / 30)
            scene.draw(surf)
            if i == 0:
                pygame.image.save(surf, out / f"c{chapter}_antes.png")
            draw_layers(scene, surf, ui)
            post.render(surf, ui, i / 30, leader_uv(scene), dusk)
            img = np.frombuffer(fbo.read(components=3), dtype="u1").reshape(H, W, 3)[::-1]
            frame = pygame.image.frombuffer(np.ascontiguousarray(img).tobytes(), (W, H), "RGB")
            pygame.image.save(frame, frames_dir / f"{i:03d}.png")
            if i == 0:
                pygame.image.save(frame, out / f"c{chapter}_depois.png")
        ms = (time.perf_counter() - t0) / n * 1000
        print(f"capitulo {chapter}: {n} quadros, {ms:.1f} ms por quadro (desenho pygame + shader + leitura)")
        if ffmpeg.exists():
            subprocess.run([str(ffmpeg), "-y", "-loglevel", "error", "-framerate", "30", "-i",
                            str(frames_dir / "%03d.png"), "-vf", "scale=1280:-2:flags=neighbor",
                            "-pix_fmt", "yuv420p", str(out / f"c{chapter}_shader.mp4")], check=True)
        for f in frames_dir.glob("*.png"):
            f.unlink()
        frames_dir.rmdir()
    print(f"saida em {out}")


def fit_viewport(win_w: int, win_h: int) -> tuple[int, int, int, int]:
    """Maior retangulo com a proporcao da tela logica (640x604), centralizado na janela (x, y, w, h; y de baixo)."""
    k = min(win_w / W, win_h / H)
    w, h = max(1, round(W * k)), max(1, round(H * k))
    return (win_w - w) // 2, (win_h - h) // 2, w, h


def live(chapter: int) -> None:
    """Janela ao vivo com o shader em tempo real.
    Setas andam, 1-4 mudam a hora, F11 (ou Option+Enter) alterna tela cheia, a janela pode ser redimensionada, ESC sai."""
    pygame.init()
    info = pygame.display.Info()                 # maior escala que cabe no monitor (como o jogo faz)
    fits = [k for k in (1, 1.5, 2, 3) if W * k <= info.current_w and H * k <= info.current_h - 60] or [1]
    scale = max(k for k in fits if k <= 2) if any(k <= 2 for k in fits) else 1
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)      # macOS: so entrega OpenGL 3+
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)      # no "core profile"
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, True)
    pygame.display.set_mode((int(W * scale), int(H * scale)), pygame.OPENGL | pygame.DOUBLEBUF | pygame.RESIZABLE)
    pygame.display.set_caption("Force Tactics - previa de shaders (1-4: hora, F11: tela cheia, ESC: sair)")
    ctx = moderngl.create_context()
    scene = make_scene(chapter)
    post = ShaderPost(ctx, terrain_mask(scene), town_uvs(scene))
    surf = pygame.Surface((W, H))
    ui = pygame.Surface((W, H), pygame.SRCALPHA)
    clock, t, dusk = pygame.time.Clock(), 0.0, 0.6
    while True:
        dt = clock.tick(60) / 1000
        t += dt
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                return
            if ev.type == pygame.KEYDOWN and (ev.key == pygame.K_F11 or
                                               (ev.key == pygame.K_RETURN and ev.mod & pygame.KMOD_ALT)):
                pygame.display.toggle_fullscreen()
                continue
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                dusk = {pygame.K_1: 0.0, pygame.K_2: 0.45, pygame.K_3: 0.7, pygame.K_4: 0.95}[ev.key]
            scene.handle_event(ev)
        scene.update(dt)
        draw_layers(scene, surf, ui)
        win_w, win_h = pygame.display.get_window_size()
        ctx.screen.use()
        ctx.viewport = (0, 0, win_w, win_h)
        ctx.clear(0.0, 0.0, 0.0)                   # faixas pretas
        ctx.viewport = fit_viewport(win_w, win_h)
        post.render(surf, ui, t, leader_uv(scene), dusk)
        pygame.display.flip()


if __name__ == "__main__":
    if "--live" in sys.argv:
        rest = [a for a in sys.argv[1:] if a != "--live"]
        live(int(rest[0]) if rest else 1)
    else:
        render_previews()
