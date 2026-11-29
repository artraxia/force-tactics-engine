# Force Tactics — Documento de Design

Tactical RPG inspirado em Shining Force II. Python 3.12+, **pygame-ce** + **Tiled**.

## Decisões tomadas

| Tema | Decisão |
|---|---|
| Engine gráfica | pygame-ce; mapas desenhados no Tiled e lidos com pytmx |
| Arquitetura | `core/` é Python puro (sem pygame); `presentation/` só desenha e lê input |
| Tiles | 32×32; assets provisórios gerados localmente, tudo gratuito |
| Turnos | Estilo SF2: cada unidade age individualmente, ordem por Agilidade + aleatoriedade |
| Movimento | 4 direções, custo por terreno × tipo de movimento; inimigos bloqueiam, aliados podem ser atravessados |

## Atributos principais (7)

| Sigla | Atributo | Uso principal |
|---|---|---|
| FOR | Força | Dano físico |
| DES | Destreza | Acerto, esquiva, ordem de turno, **movimento** |
| INT | Inteligência | MP e poder mágico |
| SOR | Sorte | Crítico, esquiva, drops |
| CAR | Carisma | Aura de liderança, recrutamento, preços, hesitação inimiga |
| CON | Constituição | HP, resistência, **movimento** |
| DEF | Defesa | Redução de dano físico |

### Derivados (implementado em `core/characters/derived.py`)

Atributos efetivos = base + bônus de acessório.

| Derivado | Fórmula |
|---|---|
| HP máx | pool de HP (classe + ganhos por level) + CON × 1 |
| MP máx | pool de MP + INT × 0.5 (só classes mágicas; demais = 0) |
| Ataque | FOR + ataque da arma |
| Defesa | DEF |
| Poder mágico | INT + magia da arma (cajado) |
| Agilidade | DES (o sorteio da ordem de turno fica na Fase 4) |
| Acerto | DES × 2 + SOR ÷ 2 + acerto da arma |
| Esquiva | DES × 2 + SOR ÷ 2 |
| Crítico % | SOR ÷ 2 + DES ÷ 5 + crítico da arma |
| **MOV** | base_mov da classe + min(teto da classe, (DES + CON) ÷ 40) |
| Aura de liderança | CAR ÷ 10 (bônus para aliados adjacentes — aplicado na Fase 3) |
| Desconto em loja | min(25%, CAR ÷ 4) |
| Hesitação inimiga | min(20%, CAR ÷ 5) |

### Evolução (`core/characters/progression.py`)
- 100 XP = 1 level. XP excedente é mantido.
- Cada atributo tem **taxa de crescimento por classe** (`data/classes.json`): 80 = 80% de +1;
  125 = +1 garantido e 25% de +2. Classes rápidas (Cavaleiro, Alado) crescem mais em DES/CON e ganham MOV antes.
- HP/MP: pool cresce um valor sorteado em `hp_growth`/`mp_growth` + o efeito de CON/INT.
- **Promoção** a partir do level 20 (`promotion_level`): level volta a 1, atributos mantidos
  + `promotion_bonus` da nova classe, HP/MP restaurados. Classes promovidas mantêm todas as armas da anterior.
- Todo sorteio recebe um `random.Random` explícito → resultados reproduzíveis com seed.

### Curva de referência (média de 200 simulações, sem arma)

| Classe | Nv | HP | MP | ATQ | DEF | AGI | MOV |
|---|---|---|---|---|---|---|---|
| Guerreiro | 1 / 20 | 19 / 78 | 0 | 7 / 31 | 6 / 25 | 5 / 20 | 5 / 6 |
| Cavaleiro | 1 / 20 | 17 / 77 | 0 | 6 / 27 | 6 / 23 | 6 / 27 | 7 / 8 |
| Mago | 1 / 20 | 11 / 39 | 14 / 56 | 2 / 6 | 3 / 10 | 5 / 18 | 5 / 5 |
| Paladino (promovido +10) | — | 122 | 0 | 40 | 35 | 40 | 8–9 |

Para rebalancear, edite `data/classes.json` (crescimentos) ou as constantes no topo de `derived.py`.

### Carisma (CAR)
- **Aura de liderança:** aliados adjacentes ganham bônus de acerto/defesa proporcional ao CAR.
- Recrutar personagens / convencer inimigos.
- Desconto em lojas.
- Chance de o inimigo hesitar (perder o turno ou recuar).

## Terrenos (`data/terrains.json`)

| Terreno | Inf | Cav | Voa | Aqu | Land Effect | Extra |
|---|---|---|---|---|---|---|
| Planície | 1 | 1 | 1 | 3 | 15% | |
| Floresta | 2 | 3 | 1 | ✗ | 30% | |
| Montanha | 3 | ✗ | 1 | ✗ | 30% | |
| Água rasa | 3 | ✗ | 1 | 1 | 0% | |
| Água funda | ✗ | ✗ | 1 | 1 | 0% | |
| Estrada | 1 | 1 | 1 | ✗ | 0% | |
| Vila | 1 | 1 | 1 | 3 | 15% | regenera 10% HP/turno |

Land Effect = % de redução do dano recebido por quem está na casa.

## Combate (`core/combat/`)

Constantes de balanceamento no topo de `core/combat/formulas.py` e `experience.py`.

### Ataque físico — sequência (estilo SF2)
1. **Hesitação:** chance = `hesitação%` do defensor (Carisma) → o atacante perde a ação.
2. **Golpe** do atacante.
3. **Ataque duplo:** chance = (AGI atacante − AGI defensor) × 2%, máx. 25%.
4. **Contra-ataque:** se o defensor sobreviveu e o atacante está no alcance da arma dele.
   Chance = 20% + (AGI defensor − AGI atacante) × 2%, entre 5% e 50%.

### Fórmulas
| Item | Fórmula |
|---|---|
| Acerto % | 75 + (acerto + aura×5 − esquiva do alvo) × 0.5, entre 5% e 99% |
| Dano | max(1, ATQ − (DEF alvo + aura alvo×2) × 0.75) × (100 − Land Effect)% ± 10% |
| Crítico % | crítico − SOR do alvo ÷ 4, entre 0% e 50%; dano × 1.5 |
| Aura de liderança | maior `CAR ÷ 10` entre aliados **adjacentes** (não acumula) |
| Dano mágico | (poder da magia + poder mágico × 0.5 − INT alvo ÷ 4) × (100 − LE)% ± 10%; sempre acerta |
| Cura | poder da magia + poder mágico × 0.5 |
| Alcance | distância de Manhattan; arma define [mín, máx] (arco 2–3, dardo 1–2) |

### Magias (`data/spells.json`)
Cada magia tem níveis com MP, poder, alcance e área (raio). Classes aprendem por nível
(`spells` em `data/classes.json`); após a promoção, as magias da classe anterior são mantidas.

| Magia | Tipo | Quem aprende |
|---|---|---|
| Chama 1–4 | dano | Mago (1, 8, 16), Arquimago (nível 4 no Nv 5) |
| Gelo 1–3 | dano | Mago (4, 12, 20), Bispo (5, 15) |
| Raio 1–3 | dano em área grande | Arquimago (1, 10, 20) |
| Cura 1–4 | cura | Clérigo (1, 6, 12, 18) |
| Aura 1–3 | cura em área | Bispo (1, 10, 20) |

### Dreno (`spells.json` → `drain_pct`)
Magias de dano com `drain_pct` têm essa chance (%) de devolver ao conjurador, como HP, o total de dano causado
(limitado ao HP que falta). Dreno do Necromante: 60%. O log mostra "X drena N HP!" e a previsão de magia indica o dreno;
a IA soma a cura esperada à pontuação da magia.

### Experiência
- Dano: 40 × (dano ÷ HP máx do alvo) × fator de nível; **abate** +50 × fator.
- Fator de nível: 1 + 0.1 × (nível efetivo do alvo − do atacante), entre 0.1 e 2.0
  (nível efetivo = nível + 20 por promoção).
- Cura: 10 XP por alvo curado. Erro: 1 XP. Máximo 100 XP por ação. Só aliados ganham XP.

### Referência de balanceamento (`python tools/balance_report.py`)
| Duelo (planície) | golpes p/ derrotar | acerto |
|---|---|---|
| Guerreiro Nv1 × Goblin Nv1 | 1.8 | 79% |
| Goblin Nv1 × Guerreiro Nv1 | 2.4 | 68% |
| Goblin Nv10 × Guerreiro Nv10 | 5.1 | 67% |
| Guerreiro Nv20 × Guerreiro Nv20 | 4.3 | 74% |

## Turnos e IA (`core/turns/`)

### Ordem de turnos (estilo SF2)
- A cada rodada, todas as unidades vivas recebem iniciativa = **AGI × sorteio entre 0.85 e 1.15**
  e agem uma vez, da maior para a menor, misturando aliados e inimigos.
- No início do turno de uma unidade, terrenos com `hp_regen_pct` (Vila) recuperam HP.
- `Battle` (`core/turns/battle.py`) controla rodadas, turno atual, mover/desfazer, atacar,
  lançar magia e o estado da batalha: `ongoing`, `victory` (sem inimigos), `defeat` (sem aliados).

### IA (`core/turns/ai.py`) — determinística
Para cada casa alcançável, avalia cada ação possível e escolhe a de maior pontuação:
| Ação | Pontuação |
|---|---|
| Ataque | acerto% × dano + 30 × acerto% se provavelmente mata − 0.5 × dano esperado do contra-ataque + 5 × % de HP que falta no alvo + 0.1 × Land Effect da casa |
| Magia de dano | soma do dano nos alvos da área (+30 por abate) − 0.5 × MP |
| Magia de cura | HP total recuperado (só se ≥ 8) − 0.5 × MP |

Sem nenhuma ação possível:
- `aggressive` (padrão): avança pelo caminho mais curto até uma casa de onde atacaria o oponente mais próximo;
- `hold`: fica parado até alguém entrar no alcance (campo `"ai"` em `data/test_battle_units.json`).

### Ferramentas
- `python tools/autoplay.py 50` — IA × IA em 50 batalhas (procura travamentos e mede o equilíbrio).
  Mapa de teste atual: heróis vencem 50/50, média 5.5 rodadas.

## Integração (Fase 5)

### Campanha e objetivos (`core/events/`)
- `data/campaign.json` aponta a primeira batalha; cada `data/battles/<id>.json` define mapa, objetivo,
  quem **entra no grupo** (`joins`), posições iniciais do grupo, inimigos (com `ai`) e a próxima batalha.
- Objetivos: `defeat_all` ou `defeat_boss` (+ `boss`). `leader`: se esse herói cair, é derrota (como no SF2).
- O grupo persiste entre batalhas (níveis, XP, itens). Na vitória, todos são restaurados e o jogo salva.
- Derrota → "tentar de novo" volta ao início da batalha (último save da campanha).

| Batalha | Mapa | Objetivo | IA × IA (`tools/autoplay.py`) |
|---|---|---|---|
| 1. Ponte do Rio | 20×15 | derrotar todos (proteja Aldo) | heróis vencem 96% |
| 2. Fortaleza Goblin | 30×22 | derrotar o Rei Goblin (proteja Aldo); Gael entra no grupo | heróis vencem ~69% |

### Save/load (`core/events/save.py`, pasta `saves/`)
- `slot1.json`: campanha (novo jogo e a cada vitória). "Continuar" no título.
- `quicksave.json`: batalha em andamento — **F5** no início do turno de um aliado, **F9** carrega.
  Guarda unidades, posições, HP/MP, itens, rodada, fila de turnos e o estado do sorteio (o resultado continua idêntico).
- Gravação atômica (arquivo temporário + renomear) e campo `version`.

### Itens consumíveis (`data/items.json` → `consumables`)
| Item | Efeito |
|---|---|
| Erva Medicinal | +15 HP |
| Semente da Cura | +40 HP |
| Água de Mana | +10 MP |
| Água da Força | +2 FOR permanente |
| Leite Protetor | +2 DEF permanente |
Até 4 itens por personagem; uso em si mesmo ou em aliado adjacente; consome o turno; dá 10 XP se tiver efeito.

### Apresentação
- **Sprites** 32×32 por classe gerados por `tools/generate_sprites.py` (2 quadros, versão azul/vermelha,
  detalhes dourados nas classes promovidas). Trocar por arte definitiva = substituir os PNGs em `assets/sprites/`.
- **Câmera**: janela de 20×15 casas, segue o cursor com margem de 3 casas; setas na borda indicam mais mapa.
- **Tela de batalha lateral** (`presentation/battle_cutscene.py`): aliado à direita, inimigo à esquerda,
  fundo conforme o terreno de cada um, investida, flash, números, barras de HP animadas, esquiva, desaparecimento.
  Reproduz o resultado já calculado pelo core. **Z** pula; **A** liga/desliga.
- **Título** (Novo jogo / Continuar / Sair) e cartão de abertura com o objetivo de cada batalha.

## Cidade entre batalhas (Fase 6, `core/town/` + `presentation/town_scene.py`)

Antes de cada batalha (exceto a primeira, quando o grupo ainda não existe) o jogo abre a cidade definida
em `data/battles/<id>.json` → `"town"` (nome, saudação, estoque de armas/itens/materiais). Sem `town`
abre um "Acampamento" só com Ferreiro, Igreja e Quartel.

- **Inventário do grupo** (`Inventory`): ouro, até 60 itens (`ItemRef` kind/id/upgrade) e materiais
  empilhados. Salvo na campanha. `campaign.json` → `start_gold`.
- **Ouro e drops**: `reward_gold` na batalha, `gold`/`drops` por inimigo
  (`{"material": id, "chance": %}` ou `{"item": {...}}`). Recolhidos na hora da morte (`Battle._harvest`)
  e entregues em `complete_battle`; ficam no quicksave.
- **Lojas**: desconto = `shop_discount_pct` do líder (`party[0]`, Carisma). Venda a 50%.
- **Ferreiro** (`core/town/forge.py`): armas vão de +0 a +5 (`+2 ATQ` por nível; cajados `+1 ATQ +1 MAG`;
  `+2 acerto` a cada 2 níveis). Materiais por tier: bronze/ferro usa Minério de Ferro e Barra de Aço;
  aço usa Barra de Aço e Mithril; lendária usa Mithril e Fragmento Lendário; armas de magia pedem
  Cristal de Mana. Ouro: 25% do preço × nível. **Reforja**: arma de aço no +5 + Pedra da Alma + 2× o preço
  vira a lendária do mesmo tipo (`reforge_to`).
- **Igreja**: promoção (nível ≥ 20) e salvar.
- **Quartel → tela de equipar** (`presentation/equip_view.py`): partes do corpo à esquerda
  (Arma, Cabeça, 2 brincos, Pescoço, Camisa interna, 4 anéis, 4 espaços de bolsa) e inventário filtrado à direita,
  com comparação de stats antes de confirmar. `D` tira o item e manda para o inventário.

### Elenco e formação (`data/roster.json`, `presentation/party_select.py`)
Todos os heróis são criados na reserva ao iniciar o jogo (`new_campaign(data, catalog, rng)`); a tela de
formação (grupos por classe) escolhe quem entra, até `len(start_positions)` da próxima batalha (6 na 1ª, 9 na 2ª).
`CampaignState.party` = em campo, `reserve` = fora, `everyone` = todos; `set_party(nomes)` troca a formação
(líder sempre primeiro) e `suggested_party(n)` dá a sugestão (ordem do roster). O Quartel equipa todos
(inclusive a reserva) e abre a formação de novo. Batalhas não têm mais `joins` (recrutas futuros ainda podem usá-lo).

### Afinidade de terreno (`classes.json` → `affinity`, `core/combat/affinity.py`)
Classe com `affinity` ganha bônus quando está sobre um dos terrenos listados ou a até `radius` casas dele:
`hp_regen_pct` (vale no lugar da regeneração do terreno se for maior), `attack_pct` (multiplica o ataque
antes da defesa) e `mov_pct` (MOV extra, mínimo +1). Tritão/Senhor das Marés: água rasa/profunda, raio 1,
+13% HP/turno (30% acima da vila), +15% ATQ, +15% MOV. O painel mostra "Afinidade" em verde quando ativa.

### Equipamento por partes do corpo (`Character.equipment`)
Acessórios têm `kind` (ring/necklace/shirt/earring/head) e encaixam nos slots de `EQUIP_SLOTS`.
Bônus de todos os slots e da arma (`Weapon.bonus`) somam em `effective_attributes` (nunca abaixo de 0).
Saves antigos com `"accessory"` continuam carregando.

### Classes e armas
Tipos: sword, axe, lance, spear, bow, crossbow, dagger, staff, rod, natural. Nova classe **Ladino → Assassino**
(adaga + besta, MOV 6, muito DES/SOR, crítico alto). Guerreiro ganhou adaga, Atirador besta, Mago adaga, Sacerdote bastão.
37 armas em 4 tiers (bronze/ferro/aço/lendária; lendárias só por drop ou reforja), 17 acessórios, 7 materiais.

## Temas de tileset (`tools/themes.py`, `tools/build_theme.py`, `tools/map_library.py`)
Cinco biomas com os **mesmos 32 slots** (chão ×3, detalhes ×2, estradas ×3, floresta ×3, árvore, arbusto, rocha ×3,
8 decorações do tema, casas ×2, marco, cerca, pontes ×2, placa, campo) + 16 de líquido (lago 3×3, cantos internos,
fundo) + 16 transições fundo→raso geradas por código. Cada tema vira `assets/tilesets/<tema>.png` + `maps/<tema>.tsx`;
o terreno de jogo de cada slot vem do tema (ex.: slot "forest" = `dense_forest` na floresta densa, `palm_grove` no deserto).
Os mapas em `map_library.py` usam uma legenda única (`. F M w W = V 1..8`) e indicam o tema; `build_maps.py` gera o
`.tmx` com autotile. Prompts por tema: `tools/gen_theme_prompts.py` → `assets/concept/prompts/theme_*.txt`
(líquido em 1:1 — em 16:9 o Gemini bagunça a grade 4×4).
Terrenos novos em `terrains.json`: forest_floor, dense_forest, sand, dune, ruins, quicksand, palm_grove, mud,
swamp_water, dead_forest, mound, bog, ash, scorched_forest, volcanic_rock, lava.

## Roadmap

- [x] **Fase 0** — Setup (venv, pygame-ce, pytmx, pytest, Tiled)
- [x] **Fase 1** — Engine de Terreno (grid, terrenos, Dijkstra, leitura .tmx, cena navegável)
- [x] **Fase 2** — Engine de Personagem (7 atributos, 7 classes + 7 promoções + 3 monstros, derivados, XP, level up, promoção, equipamento, save/load)
- [x] **Fase 3** — Engine de Combate (acerto/dano/crítico + land effect, duplo, contra-ataque, hesitação, aura, 5 magias em área, cura, XP)
- [x] **Fase 4** — Turnos + IA (ordem por agilidade, regeneração em vila, IA com ataque/magia/cura, comportamentos aggressive/hold, vitória/derrota)
- [x] **Fase 5** — Integração (campanha com 2 batalhas, objetivos, save/load, itens, sprites, câmera, tela lateral, título)
- [x] **Fase 6** — Cidade (lojas com desconto por Carisma, ferreiro com materiais e reforja, igreja, tela de equipar por partes do corpo, ouro e drops, Ladino/Assassino)

## Pendências conhecidas / próximos passos
- Unidades voadoras: decidir se o Land Effect do terreno abaixo deve valer para elas.
- Arte definitiva (tileset e sprites) e som/música.
- Igreja: reviver (hoje todos voltam inteiros após a vitória, então não há caídos entre batalhas).
- Batalha 3+ com drops de Pedra da Alma / Fragmento Lendário para a reforja acontecer de fato.
- Recrutamento por Carisma e diálogos/eventos no mapa (gatilhos por casa ou rodada).
- IA usando itens; inimigos com comportamento "patrulha"/"guardar área".
