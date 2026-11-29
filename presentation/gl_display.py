"""Saida por placa de video (OpenGL via moderngl): efeitos de luz no mapa-mundi.

O jogo continua desenhando tudo com pygame-ce. Com os efeitos ligados, a janela e aberta em modo OpenGL e cada
quadro chega a tela por aqui:
  - mapa-mundi: a camada do mapa (tela logica 640x604) passa pelo shader de luz (agua ondulando, lava com brilho e
    calor, nuvens, hora do dia, tocha do lider e luzes das cidades) ja na resolucao da janela; por cima vai a
    camada de interface (nomes, painel, recompensas) com o texto nitido, sem efeito nenhum;
  - demais telas: o quadro pronto (ja ampliado, com texto nitido) e so copiado para a janela.
Qualquer erro aqui faz o Game voltar para a janela comum (presentation/game.py). Detalhes do shader:
tools/shader_preview.py (previa com a mesma ideia).
"""
from __future__ import annotations

import moderngl
import numpy as np
import pygame

VERT = """
#version 330
in vec2 pos;
out vec2 uv;
void main() { uv = pos * 0.5 + 0.5; gl_Position = vec4(pos, 0.0, 1.0); }
"""

COPY_FRAG = """
#version 330
uniform sampler2D tex;
in vec2 uv;
out vec4 color;
void main() { color = texture(tex, vec2(uv.x, 1.0 - uv.y)); }
"""

WORLD_FRAG = """
#version 330
uniform sampler2D frame;     // camada do chao (tela logica)
uniform sampler2D mask;      // R agua, G lava, B mata (uma casa por texel do mapa inteiro, filtro linear)
uniform float t;
uniform vec2 region;         // fracao da tela logica ocupada pelo mapa (x, y); fora dela: sem efeito
uniform vec2 grid;           // casas do mapa inteiro
uniform vec2 cam;            // primeira casa visivel (camera da batalha; 0 no mapa-mundi)
uniform vec2 view_tiles;     // casas visiveis
uniform vec2 frame_px;       // tamanho da tela logica
uniform vec2 torch;          // luz quente em uv da area visivel (x < 0: sem tocha)
uniform vec2 light_pos[8];   // luzes em uv da area visivel
uniform vec3 light_col[8];
uniform float light_rad[8];
uniform float light_day[8];  // quanto a luz aparece de dia (cidades 0; magias acendem mesmo de dia)
uniform int n_lights;
uniform float dusk;          // 0 dia ... 1 noite
uniform float vignette;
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
    vec2 st = vec2(uv.x, 1.0 - uv.y);
    if (st.x > region.x || st.y > region.y) { color = texture(frame, st); return; }
    vec2 m = st / region;                          // uv da area visivel do mapa
    vec2 w = (cam + m * view_tiles) / grid;        // uv no mapa inteiro (mascara, ruidos presos ao chao)
    vec3 k = texture(mask, w).rgb;
    float water = smoothstep(0.25, 0.75, k.r), lava = smoothstep(0.25, 0.75, k.g);
    vec2 px = 1.0 / frame_px;
    vec2 g = w * grid / 20.0;                      // escala dos ruidos: igual em mapas de tamanhos diferentes
    vec2 wave = vec2(sin(g.y * 90.0 + t * 2.2) + sin((g.x + g.y) * 55.0 - t * 1.7),
                     cos(g.x * 80.0 - t * 1.9)) * 1.1 * px * water;
    vec2 heat = vec2(0.0, (fbm(g * 18.0 + vec2(0.0, -t * 1.4)) - 0.5) * 3.0) * px * lava;
    vec3 c = texture(frame, st + wave + heat).rgb;

    float glint = pow(max(0.0, sin((g.x * 2.0 - g.y) * 60.0 + t * 3.0) * fbm(g * 40.0 + t * 0.3)), 6.0);
    c += water * glint * vec3(0.55, 0.65, 0.75);
    c = mix(c, c * vec3(0.92, 1.0, 1.08), water * 0.5);
    float pulse = 0.6 + 0.4 * sin(t * 2.0 + fbm(g * 10.0) * 6.28);
    c += lava * pulse * vec3(0.55, 0.18, 0.02) * (0.6 + fbm(g * 25.0 - t * 0.5));
    float cloud = smoothstep(0.55, 0.8, fbm(g * 3.0 + vec2(t * 0.025, t * 0.012)));
    c *= 1.0 - 0.22 * cloud * (1.0 - dusk);

    vec3 day = vec3(1.0), sunset = vec3(1.0, 0.8, 0.62), night = vec3(0.30, 0.36, 0.58);
    vec3 ambient = dusk < 0.5 ? mix(day, sunset, dusk * 2.0) : mix(sunset, night, (dusk - 0.5) * 2.0);
    vec2 aspect = vec2(view_tiles.x / view_tiles.y, 1.0);
    vec3 warm = vec3(1.0, 0.62, 0.3);
    vec3 lit = vec3(0.0);
    if (torch.x >= 0.0)
        lit += warm * 0.9 * dusk * smoothstep(0.20, 0.0, length((m - torch) * aspect)) * (0.85 + 0.15 * noise(vec2(t * 6.0)));
    for (int i = 0; i < 8; i++) {
        if (i >= n_lights) break;
        float f = smoothstep(light_rad[i], 0.0, length((m - light_pos[i]) * aspect));
        lit += light_col[i] * f * (dusk + light_day[i]) * (0.9 + 0.1 * noise(vec2(t * 2.0, float(i))));
    }
    float spill = 0.0;
    for (int i = -3; i <= 3; i++) for (int j = -3; j <= 3; j++)
        spill += texture(mask, w + vec2(i, j) / grid * 0.9).g;
    spill = spill / 49.0 * (0.85 + 0.15 * sin(t * 2.0));
    lit += warm * spill * 1.6 * max(dusk, 0.25);
    c *= ambient + lit;
    c += lava * vec3(0.35, 0.1, 0.0) * dusk;

    vec3 blur = vec3(0.0);
    for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
        blur += texture(frame, st + vec2(i, j) * px * 2.5).rgb;
    blur /= 25.0;
    c += max(blur - 0.72, 0.0) * 0.6;
    vec2 v = m - 0.5;
    c *= 1.0 - smoothstep(0.4, 0.9, length(v * vec2(1.1, 1.3))) * vignette;
    color = vec4(clamp(c, 0.0, 1.0), 1.0);
}
"""

WATER = {"shallow_water", "deep_water", "swamp_water"}
LAVA = {"lava"}
FOREST = {"forest", "dense_forest", "dead_forest", "palm_grove", "scorched_forest"}
DUSK_BY_CHAPTER = {1: 0.1, 2: 0.45, 3: 0.8, 4: 0.3, 5: 0.7}   # vale de dia, floresta ao entardecer, pantano a noite...
BATTLE_DUSK = 0.55            # batalhas: so parte da hora do dia (as unidades ficam por cima, sempre claras)
TOWN_LIGHT = ((1.0, 0.62, 0.3), 0.17, 0.0)          # cor, raio (uv), luz de dia
SPELL_LIGHT = {"fire": (1.0, 0.5, 0.15), "holy": (1.0, 0.95, 0.6), "heal": (0.55, 1.0, 0.6), "ice": (0.5, 0.8, 1.0),
               "bolt": (0.8, 0.85, 1.0), "drain": (0.7, 0.3, 0.9), "revive": (1.0, 0.95, 0.7),
               "ki_burst": (1.0, 0.8, 0.3), "shock": (1.0, 0.85, 0.5)}


def set_gl_attributes() -> None:
    """Antes de abrir a janela: OpenGL 3.3 "core" (o unico que o macOS entrega a partir da versao 3)."""
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG, True)


def terrain_mask(terrain) -> np.ndarray:
    out = np.zeros((terrain.height, terrain.width, 3), dtype="u1")
    for y in range(terrain.height):
        for x in range(terrain.width):
            tid = terrain.terrain_at((x, y)).id
            out[y, x] = (255 * (tid in WATER), 255 * (tid in LAVA), 255 * (tid in FOREST))
    return out


class GLPresenter:
    """Desenha os quadros do jogo na janela OpenGL atual. Criar de novo a cada set_mode (o contexto pode mudar)."""

    def __init__(self, ctx: moderngl.Context | None = None, target=None):
        self.ctx = ctx or moderngl.create_context()
        self.target = target          # framebuffer de destino (padrao: a janela); testes usam um offscreen
        quad = self.ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4").tobytes())
        self.copy = self.ctx.program(vertex_shader=VERT, fragment_shader=COPY_FRAG)
        self.world = self.ctx.program(vertex_shader=VERT, fragment_shader=WORLD_FRAG)
        self.copy_vao = self.ctx.vertex_array(self.copy, [(quad, "2f", "pos")])
        self.world_vao = self.ctx.vertex_array(self.world, [(quad, "2f", "pos")])
        self._overlay: moderngl.Texture | None = None
        self._frame: moderngl.Texture | None = None
        self._masks: dict = {}
        self.t = 0.0

    def release(self) -> None:
        try:
            self.ctx.release()
        except Exception:
            pass

    # ---------- texturas ----------
    def _texture(self, attr: str, size, components: int) -> moderngl.Texture:
        tex = getattr(self, attr)
        if tex is None or tex.size != tuple(size) or tex.components != components:
            if tex is not None:
                tex.release()
            tex = self.ctx.texture(tuple(size), components)
            tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            setattr(self, attr, tex)
        return tex

    def _mask(self, key, terrain) -> moderngl.Texture:
        if key not in self._masks:
            mask = terrain_mask(terrain)
            tex = self.ctx.texture((mask.shape[1], mask.shape[0]), 3, mask.tobytes())
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            self._masks[key] = (tex, (mask.shape[1], mask.shape[0]))
        return self._masks[key]

    # ---------- quadro ----------
    def present(self, win_size: tuple[int, int], overlay: pygame.Surface, world: dict | None, dt: float) -> None:
        """`overlay`: imagem do tamanho da janela (RGBA). Sem `world`, e o quadro inteiro; com `world`, so a
        interface, desenhada por cima do mapa com efeitos."""
        self.t += dt
        ctx = self.ctx
        (self.target or ctx.screen).use()
        ctx.viewport = (0, 0, *win_size)
        ctx.clear(0.0, 0.0, 0.0)
        if world is not None:
            frame = world["frame"]
            tex = self._texture("_frame", frame.get_size(), 3)
            tex.write(pygame.image.tobytes(frame, "RGB"))
            mask, grid = self._mask(world["key"], world["terrain"])
            p = self.world
            tex.use(0)
            mask.use(1)
            p["frame"] = 0
            p["mask"] = 1
            p["t"] = self.t
            p["region"] = world["region"]
            p["grid"] = grid
            p["cam"] = world.get("cam", (0.0, 0.0))
            p["view_tiles"] = world.get("view_tiles", grid)
            p["frame_px"] = frame.get_size()
            p["torch"] = world["torch"] if world.get("torch") else (-1.0, -1.0)
            lights = list(world.get("lights", []))[:8]
            pad = 8 - len(lights)
            p["light_pos"].write(np.array([lt[0] for lt in lights] + [(0.0, 0.0)] * pad, dtype="f4").tobytes())
            p["light_col"].write(np.array([lt[1] for lt in lights] + [(0.0, 0.0, 0.0)] * pad, dtype="f4").tobytes())
            p["light_rad"].write(np.array([lt[2] for lt in lights] + [0.0] * pad, dtype="f4").tobytes())
            p["light_day"].write(np.array([lt[3] for lt in lights] + [0.0] * pad, dtype="f4").tobytes())
            p["n_lights"] = len(lights)
            p["dusk"] = world["dusk"]
            p["vignette"] = world.get("vignette", 0.45)
            vx, vy, vw, vh = world["view"]
            ctx.viewport = (vx, win_size[1] - vy - vh, vw, vh)       # GL conta a altura de baixo para cima
            self.world_vao.render(moderngl.TRIANGLE_STRIP)
            ctx.viewport = (0, 0, *win_size)
            ctx.enable(moderngl.BLEND)
            # mistura normal (alfa "reto"): o pygame guarda a cor da camada sem multiplicar pelo alfa
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        tex = self._texture("_overlay", overlay.get_size(), 4)
        tex.write(pygame.image.tobytes(overlay, "RGBA"))
        tex.use(0)
        self.copy["tex"] = 0
        self.copy_vao.render(moderngl.TRIANGLE_STRIP)
        if world is not None:
            ctx.disable(moderngl.BLEND)
