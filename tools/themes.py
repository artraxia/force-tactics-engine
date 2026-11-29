"""Temas de tileset: os mesmos 32 slots (+16 de liquido) para todo bioma; so a descricao e o terreno de jogo mudam.

Slots do tileset principal (8x4):
  0-2 ground_a/b/c   3 ground_detail_a   4 ground_detail_b   5 road_h  6 road_v  7 road_cross
  8-10 forest_a/b/c  11 tree  12 bush    13-15 rock_a/b/c
  16-23 decor_1..8 (especificos do tema; chars '1'..'8' nos mapas)
  24-25 house_a/b    26 landmark  27 fence  28 bridge_h  29 bridge_v  30 signpost  31 field
Liquido (4x4): lago 3x3, canto interno, fundo x2, raso c/ banco  (mesmo esquema de build_water)
"""
from __future__ import annotations

SLOT_NAMES = ["ground_a", "ground_b", "ground_c", "ground_detail_a", "ground_detail_b", "road_h", "road_v", "road_cross",
              "forest_a", "forest_b", "forest_c", "tree", "bush", "rock_a", "rock_b", "rock_c"] + \
             [f"decor_{i}" for i in range(1, 9)] + \
             ["house_a", "house_b", "landmark", "fence", "bridge_h", "bridge_v", "signpost", "field"]

# cada tema: ground/forest/rock/liquid = terreno de jogo; decor = 8 x (descricao, terreno); desc = descricoes para o prompt
THEMES = {
    "grassland": dict(
        title="temperate grassland", ground="plain", forest="forest", rock="mountain", shallow="shallow_water", deep="deep_water",
        colors="grass base #5a9e48, dirt road #c4aa78, shallow water #5aa0d8, deep water #2a4a9a",
        ground_desc="plain grass", detail=("grass with small wildflowers", "grass with a few small pebbles"),
        forest_desc=("dense forest canopy", "dense forest canopy variant", "forest canopy with a small clearing"),
        tree_desc="a single round tree on grass", bush_desc="a bush on grass",
        rock_desc=("rocky grey mountain seen from above", "rocky mountain with cliffs", "mountain with a snowy peak"),
        decor=[("a fallen log on grass", "plain"), ("a hay bale on grass", "plain"), ("a stone ruin wall fragment", "mountain"),
               ("a campfire ring on grass", "plain"), ("a patch of tall grass", "forest"), ("a small pond", "shallow_water"),
               ("a wooden watchtower base", "village"), ("a dirt road curve (from bottom to right)", "road")],
        house=("a small cottage with a red tiled roof", "a small cottage with a blue roof"), landmark="a stone well",
        fence="a wooden fence", bridge="a wooden bridge", signpost="a dirt path with a wooden signpost", field="a wheat field",
        liquid_desc="shallow light-blue water with gentle ripples", liquid_deep="deep dark-blue water", shore="thin sandy strip",
    ),
    "dense_forest": dict(
        title="deep dark forest", ground="forest_floor", forest="dense_forest", rock="mountain", shallow="shallow_water", deep="deep_water",
        colors="forest floor base #3f6b35 (dark mossy green with leaf litter), dirt path #8a6a46, water #4a8cc8 / #223f85",
        ground_desc="dark forest floor with moss and leaf litter (passable ground)", detail=("forest floor with mushrooms", "forest floor with exposed roots"),
        forest_desc=("very dense dark canopy, almost black-green", "dense canopy variant with a gnarled trunk", "dense canopy with hanging vines"),
        tree_desc="a single huge old oak on forest floor", bush_desc="a fern cluster on forest floor",
        rock_desc=("mossy grey boulder cluster", "mossy cliff face", "a rocky outcrop with a cave mouth"),
        decor=[("a hollow stump", "forest_floor"), ("a fallen giant log", "dense_forest"), ("a ring of glowing mushrooms", "forest_floor"),
               ("a spider web between trunks", "dense_forest"), ("an ancient mossy statue", "mountain"), ("a small forest pond", "shallow_water"),
               ("a ruined elven arch", "forest_floor"), ("a dirt path curve (from bottom to right)", "road")],
        house=("a woodcutter's log cabin", "a treehouse base with a ladder"), landmark="a shrine stone with a lantern",
        fence="a fence of sharpened stakes", bridge="a log bridge", signpost="a path with a mossy signpost", field="a berry bush patch",
        liquid_desc="dark forest water with reflections", liquid_deep="deep dark teal water", shore="thin muddy strip",
    ),
    "desert": dict(
        title="hot sandy desert", ground="sand", forest="palm_grove", rock="dune", shallow="shallow_water", deep="deep_water",
        colors="sand base #e3c98a, dark sand #c9a86a, rock #a8865a, water #5aa0d8 / #2a4a9a",
        ground_desc="flat sand", detail=("sand with wind ripples", "sand with a few bones and pebbles"),
        forest_desc=("a cluster of palm trees seen from above", "palm cluster variant", "palm trees with a small patch of dry grass"),
        tree_desc="a single palm tree on sand", bush_desc="a dry thorny shrub on sand",
        rock_desc=("a tall sand dune with a sharp crest", "rocky sandstone mesa seen from above", "a sandstone rock pile"),
        decor=[("a cactus on sand", "sand"), ("a skeleton of a large animal in the sand", "sand"), ("broken sandstone pillar ruins", "ruins"),
               ("a quicksand patch, darker sinking sand", "quicksand"), ("a cracked dry mud flat", "sand"), ("an oasis pool edge with reeds", "shallow_water"),
               ("a sandstone temple entrance", "ruins"), ("a packed-sand road curve (from bottom to right)", "road")],
        house=("a white adobe house with a flat roof", "a desert tent with striped cloth"), landmark="a stone water well with a bucket",
        fence="a low mud-brick wall", bridge="a plank bridge", signpost="a sandy path with a signpost", field="a date palm orchard",
        liquid_desc="clear turquoise oasis water", liquid_deep="deep blue water", shore="thin wet-sand strip",
        liquid_order=dict(inner=12, inner_corner="nw", deep=3, foam=7, island=11),   # ordem da sheet 1:1 gerada
    ),
    "swamp": dict(
        title="murky swamp", ground="mud", forest="dead_forest", rock="mound", shallow="swamp_water", deep="deep_water",
        colors="mud base #6b5a3e, swamp water #4f7a5a (murky green) / deep #2f4a3c, dead wood #7a6a55",
        ground_desc="wet brown mud with puddles", detail=("mud with reeds", "mud with frog-egg puddles and bubbles"),
        forest_desc=("dead leafless trees in a cluster", "dead trees variant with hanging moss", "dead trees with a thick fog patch"),
        tree_desc="a single dead gnarled tree on mud", bush_desc="a clump of tall reeds",
        rock_desc=("a mossy earth mound", "a half-sunken rock", "a peat hill with roots"),
        decor=[("a rotting wooden dock", "mud"), ("a half-sunken skeleton", "mud"), ("a witch's cauldron on a stump", "mud"),
               ("a bog pit of black sinking mud", "bog"), ("lily pads on dark water", "swamp_water"), ("a cluster of glowing swamp lights", "mud"),
               ("a ruined stone crypt entrance", "ruins"), ("a muddy path curve (from bottom to right)", "road")],
        house=("a stilt hut with a straw roof", "a crooked witch hut"), landmark="a totem of skulls",
        fence="a rotten fence", bridge="a rickety plank bridge", signpost="a muddy path with a leaning signpost", field="a rice paddy",
        liquid_desc="murky green swamp water with scum", liquid_deep="deep dark swamp water", shore="thin muddy strip",
        liquid_order=dict(inner=3, inner_corner="ne", deep=13, foam=14, island=15),
        liquid_darken=0.72,
    ),
    "volcanic": dict(
        title="volcanic wasteland", ground="ash", forest="scorched_forest", rock="volcanic_rock", shallow="lava", deep="lava",
        colors="ash base #5a5048 (dark grey ash ground), black rock #2e2a2a, lava #ff6a1a / deep lava #c43a0a with a dark crust",
        ground_desc="dark grey ash ground", detail=("ash with glowing cracks", "ash with scattered pumice stones"),
        forest_desc=("burnt black tree trunks in a cluster", "scorched trunks with embers", "scorched trunks with a smoke patch"),
        tree_desc="a single charred tree", bush_desc="a cluster of sharp obsidian shards",
        rock_desc=("black volcanic rock pile", "a basalt column cluster", "a small volcano cone with a glowing crater"),
        decor=[("a fumarole vent with steam", "ash"), ("a pool of cooled black lava", "volcanic_rock"), ("a dragon skull", "ash"),
               ("a glowing magma crack", "lava"), ("an obsidian monolith", "volcanic_rock"), ("a sulfur yellow deposit", "ash"),
               ("a ruined black fortress gate", "ruins"), ("a stone road curve (from bottom to right)", "road")],
        house=("a blackened stone hut", "a forge building with a chimney"), landmark="a demonic altar",
        fence="a wall of jagged black rock", bridge="a stone bridge over lava", signpost="a stone path with an iron signpost", field="a field of glowing crystals",
        liquid_desc="bright orange lava with a dark crust pattern", liquid_deep="deep red-orange lava with bright cracks", shore="thin black cooled-rock rim",
        liquid_order=dict(inner=3, inner_corner="nw", deep=13, foam=14, island=15),
    ),
}
