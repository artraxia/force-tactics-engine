"""Ataques Sincronos: dois herois de classes complementares atacam juntos o mesmo inimigo.

Disponivel no turno do heroi A quando um parceiro B (de uma dupla da tabela):
  - esta a ate SYNC_RANGE casas de A;
  - ainda vai agir nesta rodada e o turno dele esta entre os proximos SYNC_WINDOW da fila;
  - a dupla ainda nao usou o ataque sincrono nesta rodada;
  - existe um inimigo no alcance de ataque (arma ou magia) de A ou de B.
Ao usar: o "abridor" da dupla age primeiro (magia, flecha, cancao, cura...) e o "finalizador" golpeia em
seguida o mesmo alvo, sem se mover; o golpe do finalizador nunca erra e ganha o efeito da dupla.
B gasta o proprio turno (sai da fila da rodada).
"""
from __future__ import annotations

from core.i18n import tr

import random
from dataclasses import dataclass, field

from core.characters import GameCatalog
from core.characters.spells import known_spells
from core.combat import experience, formulas
from core.combat.targeting import distance, weapon_range
from core.combat.unit import BattleUnit

SYNC_RANGE = 2
SYNC_WINDOW = 3

FAM = {
    "mage": {"mage", "archmage"}, "barbarian": {"barbarian", "berserker"}, "warrior": {"warrior", "gladiator"},
    "archer": {"archer", "sniper"}, "knight": {"knight", "paladin"}, "paladin": {"paladin"},
    "cleric": {"priest", "bishop", "turtle_priest", "turtle_bishop"}, "bard": {"bard", "troubadour"},
    "rogue": {"rogue", "assassin"}, "necro": {"necromancer", "lich"}, "monk": {"monk", "dragon_master"},
    "winged": {"winged_warrior", "sky_lord"},
}
ATTACKERS = (FAM["barbarian"] | FAM["warrior"] | FAM["archer"] | FAM["knight"] | FAM["rogue"] | FAM["monk"]
             | FAM["winged"] | {"merman", "tide_lord"})


@dataclass(frozen=True)
class Combo:
    id: str
    name: str
    opener: frozenset            # classes que abrem (agem primeiro)
    finisher: frozenset          # classes que finalizam
    opener_kind: str             # spell | strike | heal | song | drain
    dmg_pct: int = 0             # bonus de dano no golpe final
    pierce: int = 0              # % da defesa ignorada no golpe final
    crit: bool = False           # golpe final sempre critico
    stun: bool = False           # o alvo perde o proximo turno
    heal_pct: int = 0            # cura a dupla (% do HP maximo)
    lifesteal_to_finisher: bool = False   # dano do abridor volta como HP ao finalizador
    lifesteal_pct: int = 0       # % do dano do golpe final que volta ao finalizador
    text: str = ""


COMBOS = [
    # mais especificos primeiro
    Combo("pacto", tr('Pacto do Dragao Sombrio'), frozenset(FAM["necro"]), frozenset(FAM["monk"]), "drain",
          dmg_pct=35, lifesteal_to_finisher=True,
          text=tr('o dreno do necromante cura o monge e o golpe dele ganha +35%')),
    Combo("martelo", tr('Martelo Flamejante'), frozenset(FAM["mage"]), frozenset(FAM["barbarian"]), "spell",
          pierce=30, text=tr('fogo derrete a armadura: o golpe pesado ignora 30% da defesa')),
    Combo("lamina", tr('Lamina Ignea'), frozenset(FAM["mage"]), frozenset(FAM["warrior"]), "spell",
          dmg_pct=25, text=tr('a lamina em chamas causa +25% de dano')),
    Combo("chuva", tr('Chuva e Carga'), frozenset(FAM["archer"]), frozenset(FAM["knight"]), "strike",
          crit=True, stun=True, text=tr('a flecha atordoa (perde o turno) e a lanca acerta critico')),
    Combo("bencao", tr('Golpe Abencoado'), frozenset(FAM["cleric"]), frozenset(FAM["warrior"] | FAM["paladin"]), "heal",
          dmg_pct=20, heal_pct=15, text=tr('cura a dupla em 15% do HP e o golpe ganha +20%')),
    Combo("emboscada", tr('Emboscada'), frozenset(FAM["rogue"]), frozenset(FAM["warrior"] | FAM["barbarian"]), "strike",
          crit=True, text=tr('o ataque surpresa abre a guarda: o golpe final e sempre critico')),
    Combo("aereo", tr('Ataque Aereo'), frozenset(FAM["winged"]), frozenset(FAM["archer"]), "strike",
          dmg_pct=20, text=tr('o dardo do alto e a flecha em sequencia: +20% de dano')),
    Combo("cancao", tr('Cancao de Guerra'), frozenset(FAM["bard"]), frozenset(ATTACKERS), "song",
          dmg_pct=30, text=tr('a cancao inflama o parceiro: +30% de dano')),
    # ----- duplas inimigas (no maximo 1 ataque sincrono inimigo por rodada; ver ENEMY_KEY) -----
    Combo("pacto_morto", tr('Pacto dos Mortos'), frozenset({"bog_necromancer"}), frozenset({"zombie", "mummy"}), "drain",
          dmg_pct=20, lifesteal_to_finisher=True, text=tr('o dreno do necromante revigora o morto-vivo')),
    Combo("furia_tribal", tr('Furia Tribal'), frozenset({"goblin_shaman"}),
          frozenset({"goblin", "orc", "goblin_king", "orc_warlord"}), "spell",
          dmg_pct=25, text=tr('o xama inflama o guerreiro: +25% de dano')),
    Combo("matilha", tr('Ataque da Matilha'), frozenset({"dire_wolf"}), frozenset({"dire_wolf", "bear"}), "strike",
          dmg_pct=30, text=tr('a matilha cerca a presa: +30% de dano')),
    Combo("teia", tr('Teia e Presa'), frozenset({"giant_spider"}), frozenset({"giant_spider"}), "strike",
          stun=True, text=tr('a teia prende o alvo (perde o turno)')),
    Combo("tocaia", tr('Tocaia'), frozenset({"elf_archer"}), frozenset({"bandit", "nomad_raider"}), "strike",
          pierce=30, text=tr('a flecha abre a guarda: o golpe ignora 30% da defesa')),
    Combo("maldicao", tr('Maldicao do Pantano'), frozenset({"swamp_witch", "bog_necromancer"}),
          frozenset({"zombie", "bog_lizard", "giant_frog"}), "spell",
          pierce=30, text=tr('o miasma amolece a armadura: o golpe ignora 30% da defesa')),
    Combo("raizes", tr('Furia da Floresta'), frozenset({"corrupted_druid"}), frozenset({"treant", "bear"}), "spell",
          dmg_pct=25, text=tr('espinhos e galhos: +25% de dano')),
    Combo("tempestade", tr('Tempestade de Areia'), frozenset({"sand_djinn", "skeletal_pharaoh"}),
          frozenset({"mummy", "desert_scorpion", "nomad_raider"}), "spell",
          dmg_pct=25, text=tr('a areia cega o alvo: +25% de dano')),
    Combo("rito", tr('Rito Infernal'), frozenset({"fire_cultist", "imp"}),
          frozenset({"imp", "fire_salamander", "lava_golem"}), "spell",
          dmg_pct=25, text=tr('as chamas do rito: +25% de dano')),
]
ENEMY_KEY = "__inimigos__"      # marca em `used`: os inimigos ja fizeram um ataque sincrono nesta rodada
AI_USE_CHANCE = 50              # % de a IA usar o sincrono quando ele nao derruba o alvo


def combo_for(a: BattleUnit, b: BattleUnit) -> tuple[Combo, BattleUnit, BattleUnit] | None:
    """(combo, abridor, finalizador) para a dupla, em qualquer ordem; None se nao combinam."""
    ca, cb = a.character.char_class.id, b.character.char_class.id
    for c in COMBOS:
        if ca in c.opener and cb in c.finisher:
            return c, a, b
        if cb in c.opener and ca in c.finisher:
            return c, b, a
    return None


def _in_reach(unit: BattleUnit, target: BattleUnit, catalog: GameCatalog, battle_map=None,
              casts: str | None = None) -> bool:
    """O heroi alcanca o alvo NO SINCRONO: com a arma (o golpe sai com ela) ou, se ele abre com magia
    (casts = preferencia da magia), com uma magia de dano que ele pode pagar e que chega ate o alvo.
    Tecnicas (Tiro Focado, Kiai...) nao entram: o sincrono nao as usa."""
    lo, hi = weapon_range(unit)
    d = distance(unit.pos, target.pos)
    if lo <= d <= hi:
        return True
    return casts is not None and _best_damage_spell(unit, catalog, casts, dist=d) is not None


def _caster_pref(combo) -> str | None:
    """Preferencia de magia do abridor (ou None se o abridor nao usa magia)."""
    if combo.opener_kind not in ("spell", "drain"):
        return None
    return "drain" if combo.opener_kind == "drain" else "blaze"


def targets_for(a: BattleUnit, b: BattleUnit, units: list[BattleUnit], catalog: GameCatalog,
                battle_map=None) -> list[BattleUnit]:
    """Inimigos que podem ser alvo do sincrono: ao alcance de pelo menos um dos dois da dupla."""
    from core.combat.stealth import hidden_from
    found = combo_for(a, b)
    if not found:
        return []
    combo, opener, _ = found
    pref = _caster_pref(combo)
    return [u for u in units if u.is_alive and u.is_enemy_of(a) and not hidden_from(u, a) and not hidden_from(u, b)
            and (_in_reach(a, u, catalog, battle_map, pref if a is opener else None)
                 or _in_reach(b, u, catalog, battle_map, pref if b is opener else None))]


def options(active: BattleUnit, units: list[BattleUnit], upcoming: list[BattleUnit], used: set,
            catalog: GameCatalog, battle_map=None) -> list[tuple[BattleUnit, Combo]]:
    """Parceiros disponiveis para o heroi da vez: [(parceiro, combo)]."""
    window = upcoming[:SYNC_WINDOW]
    out = []
    if active.team == "enemy" and ENEMY_KEY in used:
        return out
    for b in units:
        if b is active or not b.is_alive or b.team != active.team or b not in window:
            continue
        if distance(active.pos, b.pos) > SYNC_RANGE:
            continue
        found = combo_for(active, b)
        if not found:
            continue
        combo = found[0]
        if pair_key(active, b) in used:
            continue
        if targets_for(active, b, units, catalog, battle_map):
            out.append((b, combo))
    return out


def pair_key(a: BattleUnit, b: BattleUnit) -> str:
    return "|".join(sorted((a.character.name, b.character.name)))


def estimate(active: BattleUnit, partner: BattleUnit, target: BattleUnit, battle_map, units, catalog) -> int:
    """Dano esperado do sincrono (sem sorte): magia/golpe do abridor + golpe certeiro do finalizador com bonus."""
    found = combo_for(active, partner)
    if not found:
        return 0
    combo, opener, finisher = found
    total = 0.0
    if combo.opener_kind in ("spell", "drain"):
        choice = _best_damage_spell(opener, catalog, prefer="drain" if combo.opener_kind == "drain" else "blaze",
                                    dist=distance(opener.pos, target.pos))
        if choice:
            sid, lv = choice
            total += formulas.spell_damage(opener, target, catalog.get_spell(sid).level(lv), battle_map, sid)
        else:
            fc = formulas.strike_forecast(opener, target, battle_map, units)
            total += fc.damage * fc.hit_pct / 100
    elif combo.opener_kind == "strike":
        fc = formulas.strike_forecast(opener, target, battle_map, units)
        total += fc.damage * fc.hit_pct / 100
    fc = formulas.strike_forecast(finisher, target, battle_map, units)
    dmg = fc.damage + (target.character.stats.defense * formulas.DEF_FACTOR * combo.pierce / 100)
    dmg *= 1 + combo.dmg_pct / 100
    if combo.crit:
        dmg *= formulas.CRIT_MULTIPLIER
    return round(total + dmg)


def ai_choice(active: BattleUnit, units: list[BattleUnit], upcoming: list[BattleUnit], used: set,
              battle_map, catalog: GameCatalog, rng: random.Random) -> tuple[BattleUnit, BattleUnit] | None:
    """(parceiro, alvo) para a IA, ou None. Sempre usa se derruba o alvo; senao, AI_USE_CHANCE% das vezes."""
    best = None
    for partner, _ in options(active, units, upcoming, used, catalog, battle_map):
        for t in targets_for(active, partner, units, catalog, battle_map):
            est = estimate(active, partner, t, battle_map, units, catalog)
            kill = est >= t.character.hp
            score = (1 if kill else 0, t.character.hp if kill else est)   # derruba o mais forte possivel
            if best is None or score > best[0]:
                best = (score, partner, t)
    if best is None:
        return None
    if not best[0][0] and rng.randrange(100) >= AI_USE_CHANCE:
        return None
    return best[1], best[2]


@dataclass
class SyncStep:
    actor: BattleUnit
    kind: str            # spell | strike | heal | song | drain
    amount: int = 0      # dano (ou cura, em heal)
    crit: bool = False
    hit: bool = True
    label: str = ""      # nome da magia / golpe


@dataclass
class SyncOutcome:
    combo: Combo
    opener: BattleUnit
    finisher: BattleUnit
    target: BattleUnit
    steps: list[SyncStep] = field(default_factory=list)
    healed: dict = field(default_factory=dict)       # unidade -> HP recuperado
    stunned: bool = False
    xp: dict = field(default_factory=dict)
    level_ups: dict = field(default_factory=dict)

    @property
    def killed(self) -> bool:
        return not self.target.is_alive

    @property
    def defeated(self) -> list[BattleUnit]:
        return [self.target] if self.killed else []


def _best_damage_spell(unit: BattleUnit, catalog: GameCatalog, prefer: str = "",
                       dist: int | None = None) -> tuple[str, int] | None:
    """Melhor magia de dano que da para pagar (e, com dist, que alcanca essa distancia)."""
    best = None
    for sid, lv in known_spells(unit.character, catalog).items():
        sp = catalog.get_spell(sid)
        if sp.kind != "damage" or sp.target != "enemy" or sp.style == "strike" or sp.weapon_range:
            continue
        for level in range(lv, 0, -1):
            lvl = sp.level(level)
            if dist is not None and not lvl.min_range <= dist <= lvl.max_range:
                continue
            if lvl.mp <= unit.character.mp:
                score = sp.level(level).power + (100 if prefer and prefer in sid else 0)
                if best is None or score > best[0]:
                    best = (score, sid, level)
                break
    return (best[1], best[2]) if best else None


def _strike_damage(att: BattleUnit, dfn: BattleUnit, battle_map, units, rng, *, guaranteed: bool,
                   crit_forced: bool = False, pierce: int = 0, dmg_pct: int = 0) -> tuple[bool, bool, int]:
    fc = formulas.strike_forecast(att, dfn, battle_map, units)
    hit = True if guaranteed else rng.randrange(100) < fc.hit_pct
    if not hit:
        return False, False, 0
    crit = crit_forced or rng.randrange(100) < fc.crit_pct
    dmg = fc.damage
    if pierce:                                   # recalcula sem parte da defesa
        d = dfn.character.stats.defense
        dmg += d * formulas.DEF_FACTOR * pierce / 100
    dmg *= (1 + dmg_pct / 100) * rng.uniform(1 - formulas.DAMAGE_VARIANCE, 1 + formulas.DAMAGE_VARIANCE)
    if crit:
        dmg *= formulas.CRIT_MULTIPLIER
    dealt = dfn.character.take_damage(max(1, round(dmg)))
    experience.record(att, dfn, dealt)
    return True, crit, dealt


def resolve_sync(active: BattleUnit, partner: BattleUnit, target: BattleUnit, battle_map, units: list[BattleUnit],
                 catalog: GameCatalog, rng: random.Random) -> SyncOutcome:
    found = combo_for(active, partner)
    if not found:
        raise ValueError("Essa dupla nao tem ataque sincrono")
    combo, opener, finisher = found
    out = SyncOutcome(combo, opener, finisher, target)
    from core.combat.stealth import reveal
    for u in (opener, finisher):                       # atacar em dupla tambem tira da fumaca
        reveal(u)
    # ----- abridor -----
    if combo.opener_kind in ("spell", "drain"):
        choice = _best_damage_spell(opener, catalog, prefer="drain" if combo.opener_kind == "drain" else "blaze",
                                    dist=distance(opener.pos, target.pos))
        if choice:
            sid, lv = choice
            level = catalog.get_spell(sid).level(lv)
            opener.character.spend_mp(level.mp)
            dmg = target.character.take_damage(max(1, round(formulas.spell_damage(opener, target, level, battle_map, sid)
                                                             * rng.uniform(0.9, 1.1))))
            experience.record(opener, target, dmg)
            out.steps.append(SyncStep(opener, "spell", dmg, label=catalog.get_spell(sid).name))
            if combo.lifesteal_to_finisher and dmg:
                out.healed[finisher] = finisher.character.heal(dmg)
        else:                                   # sem MP: golpe fisico
            hit, crit, dmg = _strike_damage(opener, target, battle_map, units, rng, guaranteed=False)
            out.steps.append(SyncStep(opener, "strike", dmg, crit, hit))
    elif combo.opener_kind == "strike":
        hit, crit, dmg = _strike_damage(opener, target, battle_map, units, rng, guaranteed=False)
        out.steps.append(SyncStep(opener, "strike", dmg, crit, hit))
        if combo.stun and hit and target.is_alive:
            from core.combat.buffs import add_buff
            add_buff(target, "stun", 1, 1)
            out.stunned = True
    elif combo.opener_kind == "heal":
        for u in (opener, finisher):
            got = u.character.heal(round(u.character.stats.max_hp * combo.heal_pct / 100))
            if got:
                out.healed[u] = out.healed.get(u, 0) + got
        out.steps.append(SyncStep(opener, "heal", sum(out.healed.values()), label=tr('Bencao')))
    else:                                       # cancao
        out.steps.append(SyncStep(opener, "song", 0, label=tr('Cancao de Guerra')))
    # ----- finalizador (nunca erra) -----
    if target.is_alive:
        _, crit, dmg = _strike_damage(finisher, target, battle_map, units, rng, guaranteed=True,
                                      crit_forced=combo.crit, pierce=combo.pierce, dmg_pct=combo.dmg_pct)
        out.steps.append(SyncStep(finisher, "strike", dmg, crit, True, label=combo.name))
    # ----- experiencia -----
    for u in (opener, finisher):
        dealt = sum(s.amount for s in out.steps if s.actor is u and s.kind in ("spell", "strike"))
        out.xp[u] = max(experience.MISS_XP, experience.damage_xp(u.character, target.character, dealt, False)
                        if dealt else experience.heal_xp(out.healed.get(u, 0)) + 5)
    if not target.is_alive:                     # bonus de abate repartido (golpe final = finalizador)
        struck = any(s.actor is finisher and s.kind == "strike" for s in out.steps)
        experience.merge(out.xp, experience.kill_xp(target, finisher if struck else opener))
    return out
