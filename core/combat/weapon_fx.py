"""Efeitos especiais de armas (lendarias e epicas). Em items.json: "effects": {nome: valor}.

Golpe (atacante):
  lifesteal      %  do dano causado volta como HP
  hp_on_hit      HP recuperado a cada acerto
  pierce         %  da DEF do alvo ignorada
  lance_pierce   %  da DEF ignorada na Perfuracao da lanca (no lugar dos 50% normais)
  double         +% de chance de ataque duplo (o teto sobe junto)
  arcane         %  do poder magico somado ao ataque fisico (50 = +MAG/2)
  crit_mult      multiplicador do critico (2.0 = dano em dobro)
  low_hp_dmg     +% de dano com o proprio HP abaixo de 50%
  vs_undead      +% de dano contra mortos-vivos
  water_dmg      +% de dano estando na agua
  poison         HP perdido pelo alvo no inicio dos 2 proximos turnos dele (nao derruba)
Magia (conjurador):
  spell_pct      +% de dano das magias        fire_pct   +% so nas de fogo
  heal_pct       +% nas curas                 tech_pct   +% nas tecnicas marciais
  mp_discount    MP a menos por magia (min 1) revive_discount  MP a menos na ressurreicao
  heal_aura      +HP na aura de cura do portador
Terreno:
  lava_immune    1 = nao sofre dano de lava/brejo
Equipamento (armaduras, roupas, acessorios):
  hp_regen       %  do HP maximo recuperado no inicio do turno
  mp_regen       MP recuperado no inicio do turno
  evasion        +esquiva          crit  +critico          counter  +% de chance de contra-ataque
  mov            +MOV              immune 1 = imune a veneno e sangramento
Arma principal, outra mao e todo o equipamento somam.
"""
from __future__ import annotations

from core.i18n import tr

from core.combat.unit import BattleUnit

UNDEAD = frozenset({"zombie", "mummy", "skeletal_pharaoh", "lich", "bog_necromancer"})
# inimigos sombrios: mortos-vivos, necromantes, bruxaria e demonios (alvo da Luz Celestial)
DARK = UNDEAD | frozenset({"necromancer", "swamp_witch", "corrupted_druid", "imp", "fire_cultist"})
HOLY_VS_DARK = {"holy": 50}     # magia -> % de dano extra contra DARK
WATER = frozenset({"shallow_water", "deep_water", "swamp_water"})
FIRE_SPELLS = frozenset({"blaze", "dragon_fire", "kiai"})
POISON_TURNS = 1     # 2 doses: no inicio dos 2 proximos turnos do alvo


def fx(unit: BattleUnit | None, key: str) -> float:
    if unit is None:
        return 0
    ch = unit.character
    total = 0
    gear = [ch.weapon, getattr(ch, "offhand", None)] + list(getattr(ch, "equipment", {}).values())
    for w in gear:
        if w is not None and hasattr(w, "effect"):
            total += w.effect(key)
    return total


def immune(unit: BattleUnit) -> bool:
    """Imune a veneno e sangramento (equipamento ou Antidoto)."""
    from core.combat.buffs import buff_pct
    return bool(fx(unit, "immune") or buff_pct(unit, "immune"))


def strike_multiplier(att: BattleUnit, dfn: BattleUnit, battle_map) -> float:
    """Bonus situacionais de dano do golpe (HP baixo, mortos-vivos, agua)."""
    mult = 1.0
    ch = att.character
    if fx(att, "low_hp_dmg") and ch.hp < ch.stats.max_hp / 2:
        mult *= 1 + fx(att, "low_hp_dmg") / 100
    if fx(att, "vs_undead") and dfn.character.char_class.id in UNDEAD:
        mult *= 1 + fx(att, "vs_undead") / 100
    if fx(att, "water_dmg") and battle_map is not None and battle_map.terrain_at(att.pos).id in WATER:
        mult *= 1 + fx(att, "water_dmg") / 100
    return mult


def after_hit(att: BattleUnit, dfn: BattleUnit, dealt: int) -> int:
    """Efeitos ao acertar: roubo de vida, cura por acerto, veneno. Devolve o HP recuperado."""
    healed = 0
    if att.is_alive:
        gain = round(dealt * fx(att, "lifesteal") / 100) + int(fx(att, "hp_on_hit"))
        if gain > 0:
            healed = att.character.heal(gain)
    poison = int(fx(att, "poison"))
    if poison and dfn.is_alive and not immune(dfn):
        from core.combat.buffs import add_buff
        add_buff(dfn, "poison", poison, POISON_TURNS)
    return healed


def spell_multiplier(caster: BattleUnit, spell_id: str, kind: str, stat: str) -> float:
    if kind == "heal":
        return 1 + fx(caster, "heal_pct") / 100
    if stat == "attack":
        return 1 + fx(caster, "tech_pct") / 100
    pct = fx(caster, "spell_pct") + (fx(caster, "fire_pct") if spell_id in FIRE_SPELLS else 0)
    return 1 + pct / 100


def holy_bonus(spell_id: str, target: BattleUnit) -> float:
    """Multiplicador da magia sagrada contra inimigos sombrios (1.0 nos demais)."""
    pct = HOLY_VS_DARK.get(spell_id, 0)
    return 1 + pct / 100 if pct and target.character.char_class.id in DARK else 1.0


def mp_cost(caster: BattleUnit, base_mp: int, kind: str) -> int:
    off = fx(caster, "mp_discount") + (fx(caster, "revive_discount") if kind == "revive" else 0)
    return max(1, base_mp - int(off)) if base_mp else 0


_TEXT = {
    "lifesteal": tr('Roubo de vida {v:g}%'), "hp_on_hit": tr('+{v:g} HP por acerto'), "pierce": tr('Perfura {v:g}% da DEF'),
    "lance_pierce": tr('Perfuracao ignora {v:g}% da DEF'), "double": tr('Ataque duplo +{v:g}%'),
    "arcane": tr('Golpe arcano (+{v:g}% da MAG)'), "crit_mult": tr('Critico x{v:g}'), "low_hp_dmg": tr('HP baixo: +{v:g}% de dano'),
    "vs_undead": tr('+{v:g}% contra mortos-vivos'), "water_dmg": tr('Na agua: +{v:g}% de dano'),
    "poison": tr('Veneno: {v:g} HP por 2 turnos'), "spell_pct": tr('Magias +{v:g}%'), "fire_pct": tr('Fogo +{v:g}%'),
    "heal_pct": tr('Curas +{v:g}%'), "tech_pct": tr('Tecnicas +{v:g}%'), "mp_discount": tr('Magias -{v:g} MP'),
    "revive_discount": tr('Reviver -{v:g} MP'), "heal_aura": tr('Aura de cura +{v:g} HP'), "lava_immune": tr('Imune a lava'),
    "hp_regen": tr('Regenera {v:g}% HP/turno'), "mp_regen": tr('+{v:g} MP/turno'), "evasion": tr('Esquiva +{v:g}'),
    "crit": tr('Critico +{v:g}'), "counter": tr('Contra-ataque +{v:g}%'), "mov": tr('MOV +{v:g}'),
    "immune": tr('Imune a veneno e sangramento'),
}


def describe(weapon) -> str:
    """Texto curto dos efeitos especiais da arma (para lojas e equipamento)."""
    return "; ".join(_TEXT.get(k, k).format(v=v) for k, v in weapon.effects)
