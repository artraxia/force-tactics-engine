"""Gera os mapas .tmx a partir dos desenhos em texto, com autotile e por tema de tileset.

    python tools/build_maps.py

Mapas vem de tools/map_library.py: {nome: {"theme": tema, "rows": [...]}}.
Legenda (igual para todo tema): . chao  F floresta  M rocha  w liquido raso  W liquido fundo  = estrada  V casa
                                 1..8 decoracao do tema (slots decor_1..8)
Regras: chao varia; estrada H/V/cruzamento pelos vizinhos e vira ponte sobre liquido; liquido raso usa lago
3x3 + cantos internos pelos 8 vizinhos; fundo suaviza para o raso; rios de 1 casa sao alargados.
Uma camada invisivel `terrain` guarda o terreno canonico de cada casa (a jogabilidade segue o desenho).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from build_theme import LIQUID_NAMES  # noqa: E402
from map_library import MAPS  # noqa: E402
from themes import SLOT_NAMES  # noqa: E402

T = {n: i + 1 for i, n in enumerate(SLOT_NAMES + LIQUID_NAMES)}   # gid = id + firstgid(1)
LAND = set(".FMV=12345678")
WATER = set("wW")


def pick(rows, x, y, rng: random.Random) -> int:
    h, w = len(rows), len(rows[0])
    ch = rows[y][x]

    def at(dx, dy):
        xx, yy = x + dx, y + dy
        return rows[yy][xx] if 0 <= xx < w and 0 <= yy < h else ch

    def bridge(dx, dy) -> bool:
        """Estrada sobre liquido (ponte): para o autotile da agua conta como agua, o rio passa por baixo."""
        if at(dx, dy) != "=":
            return False
        return (at(dx, dy - 1) in WATER and at(dx, dy + 1) in WATER) or \
               (at(dx - 1, dy) in WATER and at(dx + 1, dy) in WATER)

    def wet(dx, dy) -> str:
        c = at(dx, dy)
        return "w" if bridge(dx, dy) else c

    n, s, we, e = at(0, -1), at(0, 1), at(-1, 0), at(1, 0)
    if ch == ".":
        r = rng.random()
        return T["ground_detail_a"] if r < 0.04 else T["ground_detail_b"] if r < 0.07 else T["tree"] if r < 0.10 \
            else T["bush"] if r < 0.13 else T[rng.choice(["ground_a", "ground_a", "ground_b", "ground_c"])]
    if ch == "F":
        return T[rng.choice(["forest_a", "forest_a", "forest_b", "forest_c"])]
    if ch == "M":
        return T[rng.choice(["rock_a", "rock_a", "rock_b", "rock_c"])]
    if ch == "V":
        return T["house_a"] if (x + y) % 2 == 0 else T["house_b"]
    if ch in "12345678":
        return T[f"decor_{ch}"]
    if ch == "=":
        if n in WATER and s in WATER:
            return T["bridge_h"]
        if we in WATER and e in WATER:
            return T["bridge_v"]
        horiz, vert = (we == "=" or e == "="), (n == "=" or s == "=")
        if horiz and vert:
            return T["road_cross"]
        return T["road_v"] if vert and not horiz else T["road_h"]
    if ch in WATER:
        n, s, we, e = wet(0, -1), wet(0, 1), wet(-1, 0), wet(1, 0)
        ln, ls, lw, le = (c in LAND for c in (n, s, we, e))
        if ln and lw:
            return T["lake_nw"]
        if ln and le:
            return T["lake_ne"]
        if ls and lw:
            return T["lake_sw"]
        if ls and le:
            return T["lake_se"]
        if ln:
            return T["lake_n"]
        if ls:
            return T["lake_s"]
        if lw:
            return T["lake_w"]
        if le:
            return T["lake_e"]
        if ch == "W":   # fundo: suaviza para os lados que nao sao fundos; diagonais nao importam
            m = (n != "W") * 1 | (e != "W") * 2 | (s != "W") * 4 | (we != "W") * 8
            return T[f"deep_t{m}"] if m else T[rng.choice(["deep_c", "deep_c", "deep_foam"])]
        if wet(-1, -1) in LAND:
            return T["inner_nw"]
        if wet(1, -1) in LAND:
            return T["inner_ne"]
        if wet(-1, 1) in LAND:
            return T["inner_sw"]
        if wet(1, 1) in LAND:
            return T["inner_se"]
        return T[rng.choice(["lake_c", "lake_c", "lake_c", "shallow_sandbar"])]
    raise ValueError(ch)


def unit_positions(map_name: str) -> set[tuple[int, int]]:
    """Casas ocupadas por herois/inimigos nas batalhas que usam este mapa (nao viram liquido ao alargar)."""
    out: set[tuple[int, int]] = set()
    for f in (ROOT / "data/battles").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["map"].endswith(f"{map_name}.tmx"):
            out |= {tuple(p) for p in d["start_positions"]} | {tuple(e["pos"]) for e in d["enemies"]}
    return out


def widen_rivers(rows: list[str], keep: set[tuple[int, int]]) -> list[str]:
    """Liquido com terra dos dois lados opostos (rio de 1 casa) nao tem tile de borda: alarga para 2 casas."""
    grid = [list(r) for r in rows]
    h, w = len(grid), len(grid[0])
    changed = True
    while changed:
        changed = False
        for y in range(h):
            for x in range(w):
                if grid[y][x] not in WATER:
                    continue
                for (ax, ay), (bx, by) in (((x - 1, y), (x + 1, y)), ((x, y - 1), (x, y + 1))):
                    inside = 0 <= ax < w and 0 <= ay < h and 0 <= bx < w and 0 <= by < h
                    if inside and grid[ay][ax] in LAND and grid[by][bx] in LAND:
                        for cx, cy in ((bx, by), (ax, ay)):
                            if grid[cy][cx] == "." and (cx, cy) not in keep:
                                grid[cy][cx] = "w"
                                changed = True
                                break
    return ["".join(r) for r in grid]


CANON = {".": "ground_a", "F": "forest_a", "M": "rock_a", "w": "lake_c", "W": "deep_c", "=": "road_h", "V": "house_a"}
CANON.update({c: f"decor_{c}" for c in "12345678"})


def write_tmx(name: str, theme: str, rows: list[str]) -> None:
    rng = random.Random(hash(name) & 0xFFFF)
    rows = widen_rivers(rows, unit_positions(name))
    h, w = len(rows), len(rows[0])
    gids = [[pick(rows, x, y, rng) for x in range(w)] for y in range(h)]
    csv = ",\n".join(",".join(str(g) for g in row) for row in gids)
    terrain_csv = ",\n".join(",".join(str(T[CANON[c]]) for c in row) for row in rows)
    tmx = f'''<?xml version="1.0" encoding="UTF-8"?>
<map version="1.10" orientation="orthogonal" renderorder="right-down" width="{w}" height="{h}" tilewidth="32" tileheight="32" infinite="0" nextlayerid="3" nextobjectid="1">
 <tileset firstgid="1" source="{theme}.tsx"/>
 <layer id="1" name="ground" width="{w}" height="{h}">
  <data encoding="csv">
{csv}
</data>
 </layer>
 <layer id="2" name="terrain" width="{w}" height="{h}" visible="0">
  <data encoding="csv">
{terrain_csv}
</data>
 </layer>
</map>
'''
    (ROOT / "maps" / f"{name}.tmx").write_text(tmx, encoding="utf-8")
    print(f"maps/{name}.tmx ({w}x{h}, {theme})")


def main() -> None:
    only = sys.argv[1:]
    for name, spec in MAPS.items():
        if only and name not in only:
            continue
        write_tmx(name, spec["theme"], spec["rows"])


if __name__ == "__main__":
    main()
