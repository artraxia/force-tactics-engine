"""Exploracao do mapa-mundi: encontros aleatorios, fuga e baus.

Encontros
  - cada passo fora das cidades/paradas pode iniciar uma batalha; a chance depende do terreno (estrada < campo <
    mata/dunas) e sobe perto dos baus (zona perigosa, inimigos um pouco mais fortes);
  - depois de cada luta (ou ao chegar no mapa) ha GRACE_STEPS passos sem encontro;
  - a batalha usa o mapa e as posicoes de uma fase comum ja liberada do capitulo, com 70-100% dos inimigos dela,
    tipos do repertorio do capitulo (data/enemy_variation.json) e nivel puxado para o da fase atual da campanha;
  - rende REWARD_SCALE do ouro e XP_SCALE da experiencia de uma fase normal; a XP cai OVERLEVEL_CUT por nivel
    que o grupo estiver acima do esperado para a fase (ate MIN_XP_SCALE), para explorar dar folga sem deixar o
    grupo forte demais nos chefes (tools/sim_encounters.py); a campanha nao avanca. As 11 fases de chefe e as demais fases da rota continuam fixas.
Fuga: so em encontros, pelo menu de acao. Chance FLEE_BASE ajustada pela destreza media do grupo contra a dos
  inimigos (FLEE_MIN..FLEE_MAX); falhar gasta o turno de quem tentou.
Baus: posicoes fixas por capitulo (data/world/chapterN.json "chests"), abertos uma vez; o conteudo e sorteado ao
  abrir pela tabela LOOT (consumivel/material, equipamento comum, lendario, epico), so com equipamento que alguem do
  elenco consegue usar. Cada Novo Jogo+ soma EPIC_PER_CYCLE % de chance de epico.
"""
from __future__ import annotations

from core.i18n import tr

import json
import random
from functools import lru_cache
from pathlib import Path

from core.characters import Attribute, GameCatalog

ENCOUNTER_PREFIX = "enc_"
REWARD_SCALE = 0.6
XP_SCALE = 0.6
GRACE_STEPS = 6
CHAPTER_SIZE = 10

# chance (%) de encontro por passo, por terreno do mapa-mundi
ROAD_RATE, OPEN_RATE, ROUGH_RATE = 2.0, 5.0, 8.0
ROUGH = {"forest", "dense_forest", "dead_forest", "palm_grove", "scorched_forest", "dune"}
SAFE = {"village"}
BLOCKED = {"mountain", "volcanic_rock", "mound", "deep_water", "shallow_water", "swamp_water", "lava"}
DANGER_RADIUS = 3          # casas ao redor de um bau
DANGER_RATE_MULT = 1.8
DANGER_LEVEL_BONUS = 2     # niveis extras dos inimigos na zona perigosa
BASE_LEVEL_DELTA = 0       # encontros comuns: no nivel da fase atual
COUNT_RANGE = (0.7, 1.0)   # fracao dos inimigos da fase de origem
MAX_ENEMIES = 9
OVERLEVEL_CUT = 0.25       # XP: -25% por nivel do grupo acima do esperado para a fase
MIN_XP_SCALE = 0.10        # piso do multiplicador de XP dos encontros

FLEE_BASE, FLEE_MIN, FLEE_MAX = 75, 30, 95

# capitulo -> % (consumivel/material, equipamento comum, lendario nivel 4, epico nivel 5)
LOOT = {1: (65, 35, 0, 0), 2: (55, 40, 5, 0), 3: (45, 45, 8, 2), 4: (40, 45, 10, 5), 5: (35, 45, 12, 8)}
EPIC_PER_CYCLE = 2
MATERIAL_SHARE = 30        # % do grupo "consumivel/material" que vira material de forja
MATERIAL_WEIGHT = {"comum": (50, 1), "incomum": (30, 1), "raro": (15, 2), "muito raro": (5, 4)}  # (peso, cap. min)

ROOT = Path(__file__).resolve().parents[2]


# ---------------- terreno ----------------
def walkable(terrain_id: str) -> bool:
    return terrain_id not in BLOCKED


def step_rate(terrain_id: str, danger: bool) -> float:
    if terrain_id in SAFE:
        return 0.0
    rate = ROAD_RATE if terrain_id == "road" else ROUGH_RATE if terrain_id in ROUGH else OPEN_RATE
    return rate * (DANGER_RATE_MULT if danger else 1.0)


def chapter_of(battle_id: str) -> int:
    return (int(battle_id.split("_")[-1]) - 1) // CHAPTER_SIZE + 1


def is_encounter(battle_id: str | None) -> bool:
    return bool(battle_id) and battle_id.startswith(ENCOUNTER_PREFIX)


# ---------------- geracao da batalha ----------------
def _chain(data_dir: str | Path) -> tuple[dict, ...]:
    from core.events.variation import _chain as chain
    return chain(str(Path(data_dir)))


def _level(e: dict) -> int:
    return e.get("level", 1)


def generate(data_dir: str | Path, catalog: GameCatalog, battle_id: str, rng: random.Random,
             danger: bool = False, leader: str | None = None) -> dict:
    """Definicao crua (como data/battles/*.json) de um encontro aleatorio na altura da fase `battle_id`."""
    from core.events.variation import area_templates, generic_names, load_rules
    chain = _chain(data_dir)
    idx = next(i for i, b in enumerate(chain) if b["id"] == battle_id)
    start = idx - idx % CHAPTER_SIZE
    pool = [b for b in chain[start: idx + 1] if (b.get("objective") or {}).get("type") != "defeat_boss"]
    if not pool:
        pool = [b for b in chain[: idx + 1] if (b.get("objective") or {}).get("type") != "defeat_boss"][-1:]
    ref = pool[-1]                      # fase comum mais recente: referencia de nivel e ouro
    src = rng.choice(pool)              # mapa e posicoes
    rules = load_rules(data_dir)
    role_of = {c: r for r, classes in rules["roles"].items() for c in classes}
    templates = {c: t for c, t in area_templates(data_dir, ref["id"], CHAPTER_SIZE).items()
                 if c in role_of}             # so tipos comuns (chefes nunca aparecem em encontros)
    generic = generic_names(str(Path(data_dir)))
    by_role: dict[str, list[str]] = {}
    for cls in templates:
        by_role.setdefault(role_of.get(cls, "?"), []).append(cls)

    ref_avg = sum(_level(e) for e in ref["enemies"]) / len(ref["enemies"])
    src_avg = sum(_level(e) for e in src["enemies"]) / len(src["enemies"])
    shift = ref_avg - src_avg + BASE_LEVEL_DELTA + (DANGER_LEVEL_BONUS if danger else 0)

    n = len(src["enemies"])
    k = max(3, min(MAX_ENEMIES, n, round(n * rng.uniform(*COUNT_RANGE))))
    chosen = sorted(rng.sample(range(n), k))
    enemies = []
    for i in chosen:
        e = src["enemies"][i]
        cls = e["class"]
        if cls not in templates or e["name"] != generic.get(cls, e["name"]) or rng.randrange(100) < rules["swap_chance"]:
            same = [c for c in by_role.get(role_of.get(cls, "?"), []) if c in templates]
            cls = rng.choice(same or sorted(templates))
        t = templates[cls]
        level = round(_level(e) + shift + rng.choice((-1, 0, 0, 1)))
        level = max(1, min(catalog.get_class(cls).max_level, level))
        entry = {"name": t["name"], "class": cls, "level": level, "weapon": t.get("weapon"),
                 "pos": list(e["pos"]), "ai": "aggressive" if e.get("ai") == "hold" and rng.random() < 0.5
                 else e.get("ai", "aggressive")}
        if t.get("gold"):
            entry["gold"] = round(t["gold"] * REWARD_SCALE)
        drops = [dict(d, chance=round(d.get("chance", 100) * REWARD_SCALE)) for d in t.get("drops", [])]
        if drops:
            entry["drops"] = drops
        enemies.append(entry)

    title = tr('Zona perigosa!') if danger else tr('Emboscada!')
    intro = tr('Inimigos no caminho! Se a luta for mal, use Fugir.')
    reward = round(ref.get("reward_gold", 0) * REWARD_SCALE * k / max(1, len(ref["enemies"])))
    return {
        "id": f"{ENCOUNTER_PREFIX}{battle_id}_{rng.randrange(10**6):06d}",
        "name": title, "intro": intro, "map": src["map"],
        "objective": {"type": "defeat_all", **({"leader": leader} if leader else {})},
        "joins": [], "start_positions": src["start_positions"], "enemies": enemies,
        "next": None, "reward_gold": reward, "encounter": True, "scale_as": battle_id,
    }


# ---------------- fuga ----------------
def flee_chance(battle) -> int:
    """% de sucesso: base ajustada pela destreza media do grupo vivo contra a dos inimigos vivos."""
    def dex(units) -> float:
        units = list(units)
        return sum(u.character.attributes[Attribute.DEXTERITY] for u in units) / max(1, len(units))
    allies = [u for u in battle.living() if u.team == "ally"]
    foes = [u for u in battle.living() if u.team != "ally"]
    if not foes:
        return FLEE_MAX
    ratio = dex(allies) / max(1.0, dex(foes))
    return int(max(FLEE_MIN, min(FLEE_MAX, round(FLEE_BASE * ratio))))


def try_flee(battle) -> bool:
    return battle.rng.randrange(100) < flee_chance(battle)


# ---------------- baus ----------------
@lru_cache(maxsize=2)
def _items_raw(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sold_in(entry: dict, chapter: int) -> bool:
    shop = entry.get("shop")
    return bool(shop) and shop[0] <= chapter <= shop[1]


def _usable_classes(catalog: GameCatalog, class_ids: set[str]) -> tuple[set[str], set[str]]:
    """(classes incluindo as promocoes, tipos de arma que alguem consegue usar)."""
    classes = set(class_ids)
    for cid in list(class_ids):
        nxt = catalog.get_class(cid).promotes_to
        while nxt and nxt not in classes:
            classes.add(nxt)
            nxt = catalog.get_class(nxt).promotes_to
    types = set()
    for cid in classes:
        types |= set(catalog.get_class(cid).weapon_types)
    return classes, types


def loot_odds(chapter: int, cycle: int = 0) -> tuple[int, int, int, int]:
    supply, common, legend, epic = LOOT.get(chapter, LOOT[5])
    bonus = EPIC_PER_CYCLE * cycle
    return supply - bonus, common, legend, epic + bonus


def roll_chest(catalog: GameCatalog, chapter: int, class_ids: set[str], rng: random.Random, cycle: int = 0,
               data_dir: str | Path = ROOT / "data"):
    """Sorteia o conteudo de um bau. Devolve um ItemRef."""
    from core.town import ItemRef
    raw = _items_raw(str(Path(data_dir) / "items.json"))
    classes, types = _usable_classes(catalog, class_ids)

    def weapon_ok(wid: str) -> bool:
        return catalog.get_weapon(wid).type in types

    def acc_ok(aid: str) -> bool:
        a = catalog.get_accessory(aid)
        return a.classes is None or bool(a.classes & classes)

    def gear(tier_test) -> list:
        out = [ItemRef("weapon", wid) for wid, w in raw["weapons"].items() if tier_test(w, True) and weapon_ok(wid)]
        out += [ItemRef("accessory", aid) for aid, a in raw["accessories"].items()
                if tier_test(a, False) and acc_ok(aid)]
        return out

    supply, common, legend, epic = loot_odds(chapter, cycle)
    roll = rng.uniform(0, supply + common + legend + epic)
    if roll >= supply + common + legend:
        picks = gear(lambda e, _w: e.get("tier", 1) >= 5)
        if picks:
            return rng.choice(picks)
    if roll >= supply + common:
        picks = gear(lambda e, _w: e.get("tier", 1) == 4)
        if picks:
            return rng.choice(picks)
    if roll >= supply:
        picks = gear(lambda e, _w: e.get("tier", 1) <= 3 and _sold_in(e, chapter))
        if picks:
            return rng.choice(picks)
    if rng.randrange(100) < MATERIAL_SHARE:
        mats = [(mid, MATERIAL_WEIGHT.get(m["rarity"], (10, 1))) for mid, m in raw["materials"].items()]
        mats = [(mid, w) for mid, (w, cmin) in mats if chapter >= cmin]
        if mats:
            return ItemRef("material", rng.choices([m for m, _ in mats], [w for _, w in mats])[0])
    cons = [cid for cid, c in raw["consumables"].items() if _sold_in(c, chapter)]
    return ItemRef("consumable", rng.choice(cons or sorted(raw["consumables"])))


def xp_scale_for(party, battle_id: str, cycle: int = 0) -> float:
    """Multiplicador de XP de um encontro: XP_SCALE no nivel esperado, menos OVERLEVEL_CUT por nivel acima."""
    if cycle:                                    # Novo Jogo+: os inimigos ja acompanham o nivel do grupo
        return XP_SCALE
    from core.events.ngplus import expected_level, party_power
    over = party_power(party) - expected_level(int(battle_id.split("_")[-1]))
    return max(MIN_XP_SCALE, XP_SCALE * (1 - OVERLEVEL_CUT * max(0.0, over)))
