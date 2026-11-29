"""Le um mapa .tmx do Tiled e extrai o terreno de cada casa.

Python puro (xml da stdlib), sem pygame. Cada tile do tileset deve ter a
propriedade customizada `terrain` (ex.: "forest"). Quando varias camadas
tem tile na mesma casa, vale a camada mais acima que define `terrain`.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from core.terrain.grid import BattleMap
from core.terrain.terrain import TerrainRegistry

_GID_FLAGS_MASK = 0x1FFFFFFF  # remove bits de flip/rotacao do Tiled


def _read_tileset_terrains(tileset: ET.Element, base_dir: Path) -> tuple[ET.Element, Path]:
    source = tileset.get("source")
    if source is None:
        return tileset, base_dir
    tsx_path = base_dir / source
    return ET.parse(tsx_path).getroot(), tsx_path.parent


def _gid_to_terrain(root: ET.Element, base_dir: Path) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for ts in root.findall("tileset"):
        firstgid = int(ts.get("firstgid", "1"))
        ts_root, _ = _read_tileset_terrains(ts, base_dir)
        for tile in ts_root.findall("tile"):
            for prop in tile.iterfind("properties/property"):
                if prop.get("name") == "terrain":
                    mapping[firstgid + int(tile.get("id"))] = prop.get("value")
    return mapping


def _layer_gids(layer: ET.Element, width: int) -> list[list[int]]:
    data = layer.find("data")
    if data is None or data.get("encoding") != "csv":
        raise ValueError(
            f"Camada {layer.get('name')!r}: use 'Tile Layer Format = CSV' no Tiled"
        )
    flat = [int(v) & _GID_FLAGS_MASK for v in data.text.replace("\n", "").split(",") if v.strip()]
    return [flat[i:i + width] for i in range(0, len(flat), width)]


def load_battle_map(tmx_path: str | Path, registry: TerrainRegistry,
                    default_terrain: str = "plain") -> BattleMap:
    tmx_path = Path(tmx_path)
    root = ET.parse(tmx_path).getroot()
    width, height = int(root.get("width")), int(root.get("height"))
    gid_terrain = _gid_to_terrain(root, tmx_path.parent)

    grid: list[list[str | None]] = [[None] * width for _ in range(height)]
    for layer in root.findall("layer"):  # ordem do arquivo = de baixo para cima
        for y, row in enumerate(_layer_gids(layer, width)):
            for x, gid in enumerate(row):
                terrain = gid_terrain.get(gid)
                if terrain is not None:
                    grid[y][x] = terrain

    terrain_ids = [[t or default_terrain for t in row] for row in grid]
    return BattleMap(terrain_ids, registry)
