"""Inimigos variaveis: cada fase sorteia pequenas mudancas nos inimigos comuns (data/enemy_variation.json).

- nivel +-level_delta (perto de +-10% nos atributos);
- troca de tipo dentro do mesmo papel (rapido, pesado, atirador, mago), so com tipos que ja apareceram
  no capitulo ate esta fase (arma, nome, ouro e drops vem da ultima aparicao desse tipo);
- chefes, guardas parados ao lado do chefe, inimigos com nome especial (Chefe Bandido, Tenente Orc...)
  e entradas "fixed" nunca mudam;
- cada inimigo fica a +-budget_pct % de forca do original; o total da fase nunca fica abaixo do original
  (a variacao nao facilita a fase: os testes de IA mostraram que trocas tendem a aliviar).

O sorteio e guardado em CampaignState.enemy_rolls (no save): tentar de novo apos uma derrota repete a mesma fase.
"""
from __future__ import annotations

import json
import random
from functools import lru_cache
from pathlib import Path

from core.characters import GameCatalog, create_character

GUARD_RADIUS = 2
MAX_TRIES = 40


def load_rules(data_dir: str | Path) -> dict:
    return json.loads((Path(data_dir) / "enemy_variation.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _chain(data_dir: str) -> tuple[dict, ...]:
    """Definicoes cruas das batalhas na ordem da campanha."""
    d = Path(data_dir)
    bid = json.loads((d / "campaign.json").read_text(encoding="utf-8"))["first_battle"]
    out = []
    while bid:
        raw = json.loads((d / "battles" / f"{bid}.json").read_text(encoding="utf-8"))
        out.append(raw)
        bid = raw.get("next")
    return tuple(out)


@lru_cache(maxsize=8)
def generic_names(data_dir: str) -> dict[str, str]:
    """class_id -> nome mais comum desse tipo na campanha ("Orc"); outros nomes sao inimigos especiais."""
    from collections import Counter
    counts: dict[str, Counter] = {}
    for b in _chain(data_dir):
        for e in b["enemies"]:
            counts.setdefault(e["class"], Counter())[e["name"]] += 1
    return {c: n.most_common(1)[0][0] for c, n in counts.items()}


def area_templates(data_dir: str | Path, battle_id: str, chapter_size: int) -> dict[str, dict]:
    """class_id -> entrada de inimigo comum (ultima aparicao) no capitulo desta fase, ate ela inclusive."""
    chain = _chain(str(Path(data_dir)))
    generic = generic_names(str(Path(data_dir)))
    idx = next(i for i, b in enumerate(chain) if b["id"] == battle_id)
    start = idx - idx % chapter_size
    templates: dict[str, dict] = {}
    for b in chain[start: idx + 1]:
        for e in b["enemies"]:
            if e["name"] == generic[e["class"]]:
                templates[e["class"]] = e
    return templates


def fixed_indices(enemies: list[dict], objective: dict | None, generic: dict[str, str] | None = None) -> set[int]:
    boss = (objective or {}).get("boss")
    bosses = [e["pos"] for e in enemies if boss and e["name"] == boss]
    out = set()
    for i, e in enumerate(enemies):
        special = generic is not None and e["name"] != generic.get(e["class"], e["name"])
        if e.get("fixed") or special or (boss and e["name"] == boss):
            out.add(i)
        elif e.get("ai") == "hold" and any(abs(e["pos"][0] - b[0]) + abs(e["pos"][1] - b[1]) <= GUARD_RADIUS
                                           for b in bosses):
            out.add(i)
    return out


REF_WEAPONS = ((5, "short_sword"), (9, "long_sword"), (99, "steel_sword"))   # heroi de referencia por nivel


@lru_cache(maxsize=1024)
def _power_cached(catalog_id: int, class_id: str, level: int, weapon: str | None, ref_level: int) -> float:
    """Ameaca = dano esperado que o inimigo causa a um guerreiro de referencia (nivel `ref_level`) ao longo
    da vida dele (dano por golpe x golpes que ele aguenta). Usa as formulas do combate, sem terreno."""
    from core.combat import BattleUnit
    from core.combat.formulas import strike_forecast
    from core.terrain import BattleMap
    catalog = _CATALOGS[catalog_id]
    rng = random.Random(0)
    enemy = BattleUnit(create_character(catalog, "e", class_id, level, rng, weapon=weapon), (1, 0), "enemy")
    ref_weapon = next(w for lv, w in REF_WEAPONS if ref_level <= lv)
    hero = BattleUnit(create_character(catalog, "h", "warrior", min(ref_level, 40), random.Random(0), weapon=ref_weapon),
                      (0, 0), "ally")
    plain = BattleMap([["plain", "plain"]], _REGISTRY[0])

    def expected(att, dfn) -> float:
        f = strike_forecast(att, dfn, plain, [att, dfn])
        return max(0.5, f.damage * f.hit_pct / 100 * (1 + f.crit_pct / 200))

    hits_to_die = enemy.character.stats.max_hp / expected(hero, enemy)
    return expected(enemy, hero) * hits_to_die


_CATALOGS: dict[int, GameCatalog] = {}
_REGISTRY: list = []


def power(catalog: GameCatalog, entry: dict, ref_level: int | None = None) -> float:
    """Ameaca estimada de um inimigo contra um heroi do nivel `ref_level` (padrao: o nivel do inimigo)."""
    _CATALOGS[id(catalog)] = catalog
    if not _REGISTRY:
        from core.terrain import TerrainRegistry
        _REGISTRY.append(TerrainRegistry.from_json(Path(__file__).resolve().parents[2] / "data" / "terrains.json"))
    level = entry.get("level", 1)
    return _power_cached(id(catalog), entry["class"], level, entry.get("weapon"), ref_level or level)


def roll_enemies(raw_battle: dict, data_dir: str | Path, catalog: GameCatalog, rng: random.Random,
                 rules: dict | None = None) -> list[dict]:
    """Lista de inimigos sorteada para a fase (mesmas posicoes e comportamentos)."""
    rules = rules or load_rules(data_dir)
    enemies = raw_battle["enemies"]
    fixed = fixed_indices(enemies, raw_battle.get("objective"), generic_names(str(Path(data_dir))))
    role_of = {c: r for r, classes in rules["roles"].items() for c in classes}
    templates = area_templates(data_dir, raw_battle["id"], rules["chapter_size"])
    base = sum(power(catalog, e) for e in enemies)
    refs = [e.get("level", 1) for e in enemies]
    budget = rules["budget_pct"] / 100
    lo, hi = threat_window(budget)
    for _ in range(MAX_TRIES):
        out = []
        for i, e in enumerate(enemies):
            if i in fixed or e["class"] not in role_of:
                out.append(dict(e))
                continue
            out.append(_vary_one(e, rules, role_of, templates, catalog, rng, budget))
        if base <= sum(power(catalog, e, r) for e, r in zip(out, refs)) <= hi * base:   # total nunca abaixo
            return out
    return [dict(e) for e in enemies]


def threat_window(budget: float) -> tuple[float, float]:
    """Forca +-budget vira ameaca (dano x resistencia, ~ forca ao quadrado) entre (1-b)^2 e (1+b)^2."""
    return (1 - budget) ** 2, (1 + budget) ** 2


def _vary_one(e: dict, rules: dict, role_of: dict, templates: dict, catalog: GameCatalog,
              rng: random.Random, budget: float) -> dict:
    """Um inimigo sorteado com ameaca a no maximo `budget` da original (senao fica como esta).

    Sem troca: nivel +-level_delta. Com troca: o tipo novo pode ajustar ate 2 niveis para ficar na faixa.
    """
    lv = e.get("level", 1)
    base = power(catalog, e)
    d = rules["level_delta"]

    def fits(cand: dict) -> bool:
        cls = catalog.get_class(cand["class"])
        lo, hi = threat_window(budget)
        return 1 <= cand["level"] <= cls.max_level and lo * base <= power(catalog, cand, lv) <= hi * base

    options = [c for c in rules["roles"][role_of[e["class"]]] if c in templates and c != e["class"]]
    if options and rng.randrange(100) < rules["swap_chance"]:
        t = templates[rng.choice(options)]
        swapped = dict(e, name=t["name"], weapon=t.get("weapon"), gold=t.get("gold", 0), drops=t.get("drops", []))
        swapped["class"] = t["class"]
        cands = [dict(swapped, level=lv + k) for k in range(-2, 3)]
        cands = [c for c in cands if fits(c)]
        if cands:
            return rng.choice(cands)
    cands = [c for c in (dict(e, level=lv + k) for k in range(-d, d + 1)) if fits(c)]
    return rng.choice(cands) if cands else dict(e)


def raw_battle(data_dir: str | Path, battle_id: str) -> dict:
    return next(b for b in _chain(str(Path(data_dir))) if b["id"] == battle_id)
