# Force Tactics Engine — Tactical RPG engine in Python (pygame-ce + Tiled)

[![tests](https://github.com/artraxia/force-tactics-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/artraxia/force-tactics-engine/actions/workflows/tests.yml) ![Python](https://img.shields.io/badge/python-3.12%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

Turn-based tactical RPG engine inspired by classic 16-bit strategy RPGs, written from scratch in **Python** with
**pygame-ce** for rendering, **Tiled** maps loaded through **pytmx** and optional **OpenGL** lighting (moderngl).
The game rules live in a pure-Python `core/` package (no pygame dependency) covered by **280+ pytest tests**;
`presentation/` only draws and reads input.

This repository is the **engine plus a playable demo: Chapter 1 (10 battles, 3 towns, the Grash boss fight)**.
The full game (5 chapters, 50 battles, 11 boss fights) is developed in a private repository on top of this same engine;
the screenshots below come from it.

Engine de RPG tático por turnos com **demo jogável do Capítulo 1**: 10 batalhas, 3 cidades, lojas e ferreiro,
**mapa-múndi com exploração livre** (encontros aleatórios, fuga e baús), ordem de turnos por agilidade,
terrenos com custo de movimento, previsão de combate, magias e técnicas de arma, ataques síncronos, tela lateral de
batalha animada, promoção de classes, IA inimiga, **Novo Jogo+**, português/inglês, save/load e balanceamento
por simulação. Ao vencer o chefe do capítulo, a demo termina e libera o Novo Jogo+.

| Título | Mapa-múndi (exploração e baús) | Batalha |
|---|---|---|
| ![Título](docs/screenshots/title.png) | ![Mapa-múndi](docs/screenshots/world_map.png) | ![Batalha](docs/screenshots/battle_move_range.png) |
| **Tela lateral de ataque** | **Cidade** | **Encontro aleatório: Fugir** |
| ![Ataque](docs/screenshots/battle_cutscene.png) | ![Cidade](docs/screenshots/town.png) | ![Fugir](docs/screenshots/encounter_flee.png) |

## Destaques técnicos

- **Arquitetura em camadas**: `core/` (regras, Python puro, testável) × `presentation/` (pygame-ce). Engines independentes: terreno, personagens, combate, turnos, eventos/campanha e cidade.
- **Dados fora do código**: classes, itens, magias, terrenos, campanha, batalhas e mapas-múndi em JSON (`data/`); mapas desenhados no Tiled (`maps/`). O mesmo código roda a demo e a campanha completa; só muda o conteúdo.
- **Pathfinding** com custo por terreno × tipo de movimento (infantaria, cavalaria, voo, aquático).
- **Mapas "pintados"** (`presentation/map_paint.py`): o mapa de tiles vira uma pintura com numpy (chão com ruído, estradas, água com margem, sombras e luz).
- **Iluminação por shader** (`presentation/gl_display.py`): água e lava animadas, sombra de nuvens, hora do dia, tocha do líder, luzes das cidades e das magias; volta sozinho à janela comum sem OpenGL 3.3.
- **Texto nítido em qualquer escala** (`presentation/text.py`): a interface é desenhada em baixa resolução e os textos são redesenhados na resolução real da janela.
- **Técnicas de arma e estados**: crítico garantido, furtividade, atordoamento (chefes limitados a 1 turno), sangramento e a marionete do Pacto dos Ossos (`core/combat/techniques.py`, `core/combat/puppet.py`).
- **SP (pontos de técnica)** para as classes de combate (`core/combat/skill_points.py`): começam a batalha com 5, enchem com 30% do dano de cada acerto (mais no crítico) e pagam técnicas como Golpe Duplo, Foco Total, Investida, Escudo Refletor, Mergulho Mortal, Jato d'Água e Fúria do Norte.
- **Combate aéreo** (`core/combat/flight.py`): quem voa é mais difícil de acertar do chão (−15), arcos e bestas acertam melhor (+10); chefes voadores só ganham o bônus depois de levantar voo.
- **XP compartilhada** (`core/combat/experience.py`): o bônus de abate é repartido entre todos que causaram dano (25% para o golpe final, 75% pela proporção do dano); curas e ressurreição rendem XP proporcional ao HP recuperado.
- **Tela lateral com vários alvos**: técnicas e magias de área visitam cada alvo atingido, com um corte de velocidade entre eles.
- **Resultado na tela lateral** (`presentation/result_box.py`): derrotados, ouro, itens, XP e subidas de nível aparecem na própria cena, que só fecha quando o jogador confirma.
- **Tela lateral de suporte** (`presentation/support_scene.py`): curas, reforços e ressurreição também ganham a cena lateral, com HP enchendo, halo colorido por atributo e o caído se levantando.
- **Cantos sintetizados** (`tools/chant16.py`): voz feminina com sílabas de sonoridade celta, harpa, bordão e eco de salão de pedra para as canções da bardo (Rosc Catha, Dança do Bardo, Cétal Íce).
- **Tela de status** (`presentation/status_view.py`): personagem grande e animado, atributos com barras, combate, equipamento com ícones.
- **Reserva que evolui** (`core/events/reserve.py`): quem não lutou ganha parte do XP e acompanha o grupo.
- **Baú**: inventário num lugar só, comparado ao equipamento atual, com equipar direto.
- **Exploração procedural** (`core/events/encounter.py`): encontros gerados a partir das fases do capítulo, com orçamento de nível e XP que se ajusta ao nível do grupo; baús com tabela de raridade por capítulo.
- **IA** de inimigos (técnicas, magias, bomba de fumaça e furtividade) e **autoplay** IA × IA.
- **Balanceamento por simulação**: calibração tela a tela (`tools/balance_report_screens.py`), campanha inteira (`tools/autoplay.py`) e campanha com encontros (`tools/sim_encounters.py`). Dificuldade geral em `data/campaign.json` (`enemy_stat_pct`).
- **i18n**: texto-fonte em português, tradução inglesa em `data/i18n/en.json`, verificada por teste.
- **Persistência**: campanha (`slot1.json`, inclui posição no mapa e baús abertos) e quicksave da batalha em andamento (F5/F9).
- **Áudio original**: trilha 16 bits por síntese FM e efeitos gerados por código (`tools/music16.py`, `tools/sfx16.py`).

Veja [docs/design.md](docs/design.md) para as decisões de design.

## Instalação

```bash
git clone https://github.com/artraxia/force-tactics-engine.git
cd force-tactics-engine
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Rodar

```bash
.venv/bin/python main.py
```

**Título:** Novo jogo / Continuar (retoma a campanha salva) / Inimigos variáveis / **Idioma / Language** / Sair.

**Idiomas:** português e inglês. Trocar o idioma no título salva a escolha e reabre o jogo já no novo idioma.
O texto-fonte é o português; as traduções ficam em `data/i18n/en.json` e passam por `tr()` (`core/i18n.py`).
`.venv/bin/python tools/i18n_check.py en --missing` lista o que falta traduzir (um teste falha se faltar algo).

**Na batalha:**
- A ordem de turnos é por **agilidade** (faixa "Ordem" no rodapé, com o objetivo da batalha ao lado).
- No turno de um aliado, o alcance aparece em azul: **setas** movem o cursor (a câmera acompanha),
  **Z/Enter** confirma o destino. Depois: **Atacar / Magia (ou Técnica/Canção) / Síncrono / Item / Ficar**
  (e **Fugir** nos encontros aleatórios). No menu, **X** desfaz o movimento.
- Atacar mostra a previsão (acerto, dano, crítico, duplo, contra-ataque); Magia mostra área e dano/cura;
  Item mostra o efeito no alvo (você ou aliado adjacente).
- **SP (pontos de técnica)**: guerreiros, cavaleiros, alados, tritões, arqueiros e bárbaros não usam MP. Começam
  cada batalha com 5 SP e ganham 30% do dano de cada golpe que acerta (45% no crítico; ataque, golpe duplo ou
  contra-ataque), até o máximo (base da classe + nível). Técnicas: Golpe Duplo e Foco Total (Aldo), Investida e Escudo Refletor (cavalaria, com escudo), Mergulho
  Mortal (Caio), Jato d'Água e Escudo d'Água (Dora, só na água), Tiro Focado (Rica), Fúria Berserker e Fúria do
  Norte (Borg). A Liliana canta: **Rosc Catha** (canto de batalha, +ATQ), Dança do Bardo e **Cétal Íce** (Nv 15:
  por 4 turnos a aura dela cura 15% do HP e limpa veneno e sangramento de quem está a até 2 casas), com cantos de voz
  feminina sintetizados em `tools/chant16.py`.
- **Menu de magias agrupado**: uma linha por magia; **Esq/Dir** escolhe o nível (abre no mais forte que dá para pagar).
- Ataques e magias de dano abrem a **tela de batalha lateral** (**Z** pula, **A** liga/desliga). Técnicas e magias
  de área mostram cada alvo atingido, com um corte de velocidade entre eles.
  No fim, a cena para com o resultado (derrotados, ouro e itens, XP, subidas de nível): espera **Z** quando alguém
  cai, sobe de nível ou há espólio; num golpe comum, mostra o XP e fecha sozinha.
  Curas, reforços e ressurreição (e a Pena da Fênix) também abrem a tela lateral: o aliado fica de frente para quem
  conjura (em si mesmo, só o conjurador, no centro), com a barra de HP enchendo ou o halo do reforço.
- **XP**: cada golpe rende XP pelo dano causado. O bônus de abate é repartido: 25% para quem dá o golpe final e 75%
  entre todos que causaram dano ao inimigo, pela proporção do dano (queda por marionete ou terreno: 100% pelo dano).
  Curas rendem 5 + 30 × (HP curado ÷ HP máximo do aliado); ressuscitar rende 30 + a mesma parte.
- **Denis**: Mawashi Geri e Kiai do Dragão 2 são golpes em área com força total em um alvo, dividida entre os
  alvos quando pegam vários.
- **C** tela de status da unidade (personagem grande, atributos com barras, combate, equipamento, magias e itens) · **F5** salva a batalha (início do turno de um aliado) · **F9** carrega.
- **M** liga/desliga a música. Trilha original em `assets/music/`: versão **16 bits** com sabor medieval-celta
  (síntese FM estilo Mega Drive — rabeca, flauta, harpa, gaita de foles, bodhrán; `python tools/music16.py`)
  e a versão 8 bits de reserva (`tools/chiptune.py`). Título, batalha (Marcha da Força), cidade (jiga em 6/8) e fanfarra de vitória (toca uma vez ao vencer).
- **F11** (ou **Option/Alt+Enter**) alterna a escala da janela (1x, 1.5x, 2x, 3x; só as que cabem no monitor) e depois
  **tela cheia**; a janela também pode ser redimensionada. A imagem mantém a proporção (faixas pretas nas sobras) e os
  **textos são redesenhados na resolução real da janela**, nítidos em qualquer escala (`presentation/text.py`).
  Se algo falhar nesse redesenho, o recurso se desliga sozinho e o texto volta ao modo antigo, sem travar o jogo;
  dá para desligar no título (**Texto nítido: Sim/Não**).
- **Efeitos de luz** (título: **Efeitos de luz: Sim/Não**): com placa de vídeo OpenGL 3.3, o mapa-múndi ganha água
  ondulando, lava com brilho e calor, sombra de nuvens, hora do dia por capítulo, tocha do líder e luzes nas cidades
  (`presentation/gl_display.py`, `moderngl`). Nas batalhas, o chão ganha água e lava animadas, luz ambiente do
  capítulo e a luz colorida das magias; unidades, alcance e painel ficam por cima, sem efeito. Sem suporte ou com
  qualquer erro, o jogo volta sozinho à janela comum.
  A escolha fica salva em `saves/settings.json`.
- Vitória salva o progresso, recolhe ouro e drops dos inimigos e volta ao **mapa-múndi**; derrota permite tentar de novo.

**Mapa-múndi (exploração livre):**
- **Setas** andam casa a casa (segure para continuar); montanhas, rios e lava bloqueiam, pontes atravessam.
- **Z** entra na cidade, inicia a próxima batalha da rota (espadas cruzadas pulsando) ou abre o baú onde o líder
  está · **C** acampamento (formação, equipar) em qualquer lugar · **E** liga/desliga os encontros aleatórios.
- As batalhas da rota (incluindo as de chefe) continuam fixas. Entre elas, cada passo fora das cidades pode
  iniciar um **encontro aleatório**: mais raro na estrada, mais comum na mata e nas dunas, e bem mais comum na
  **zona perigosa** perto dos baús (inimigos 2 níveis acima).
- **Reserva evolui**: a cada vitória, quem não lutou ganha 50% da média de XP dos escalados e nunca fica mais de
  2 níveis abaixo do escalado mais fraco (sem promover, para no nível de promoção). `core/events/reserve.py`
- **S** abre a tela de status do elenco (**<- ->** troca de herói); na cidade e no acampamento, menu **Status**.
- Encontros rendem 60% do ouro e da XP de uma fase normal; a XP cai quando o grupo já está acima do nível esperado
  (quem explora ganha folga, sem passar o rodo nos chefes). Dá para **Fugir** pelo menu de ação (chance pela
  destreza do grupo contra a dos inimigos; falhar gasta o turno). Fuga deixa o grupo no lugar; derrota num
  encontro volta para a última cidade.
- **Baús**: 5 por capítulo, abertos uma vez, conteúdo sorteado ao abrir (a tabela de raridade sobe por capítulo
  e por ciclo de Novo Jogo+).
- Simulação de campanha com encontros: `.venv/bin/python tools/sim_encounters.py 8 0,2,4`.

**Formação (início do jogo e Quartel → Formação):** todos os heróis ficam disponíveis desde a primeira
tela, agrupados por classe. **Z** marca/desmarca, **C** abre a ficha, **Enter** confirma. O líder (Aldo) sempre vai;
a primeira batalha tem 6 vagas (sugestão: 6), a segunda 9. Quem fica de fora vai para a reserva e pode ser
equipado e trocado na cidade.

**Na cidade (antes de cada batalha):**
- **Baú** (cidade e acampamento): todos os itens guardados (não equipados) num lugar só, os mais novos primeiro.
  **<- ->** filtra (Tudo, Armas, Equipamentos, Itens); à direita, quem mais ganha com o item (os que não melhoram
  ninguém ficam apagados). **Z** abre a comparação e equipa em quem você escolher; o item trocado volta ao baú.
- **Loja de Armas / Loja de Itens**: **← →** alternam comprar/vender; o desconto vem do Carisma do líder.
- **Ferreiro**: aprimora armas (+1 a +5) gastando ouro e materiais (minério, aço, mithril, cristal de mana);
  **← →** troca para Reforjar (arma de aço +5 + Pedra da Alma vira lendária).
- **Igreja**: promover (nível ≥ 20) e salvar.
- **Quartel**: tela de equipar — corpo à esquerda (arma, cabeça, brincos, colar, camisa, 4 anéis, bolsa),
  inventário à direita. **Z** escolhe/equipa, **D** tira o item, **← →** troca de personagem, **C** ficha.
- **Seguir viagem** começa a batalha.

Teclas de depuração: **L** dá +100 XP à unidade sob o cursor · **P** promove (se nível ≥ 20).

## Testes

```bash
.venv/bin/python -m pytest
```

## PyCharm

1. *File → Open* nesta pasta.
2. *Settings → Project → Python Interpreter* → *Add Interpreter → Existing* → `.venv/bin/python`.
3. Clique direito em `main.py` → *Run*. Para testes, clique direito em `tests/` → *Run pytest*.

## Demo — Capítulo 1 (Descampado, 10 telas)
Ponte do Rio → Estrada dos Bandidos → Vila Saqueada → Colinas do Vento → Fortaleza Goblin (Rei Goblin) →
Travessia do Lago (primeiros orcs) → Acampamento Orc (Tenente) → Ponte de Pedra → Campos de Trigo →
Fortaleza do Senhor da Guerra (Grash, chefe final do capítulo).
Cidades: Vila da Ponte (tela 3), Cidade de Varen (5 e 7), Forte Alvorada (9 e 10, armas de aço).

## Tileset e mapas
- `assets/tilesets/terrain.png` (8x4 tiles de 32 px) foi gerado por IA e montado por
  `python tools/build_tileset.py <sheet.png>`
  (também escreve `maps/terrain.tsx` com as propriedades `terrain` e `kind` de cada tile).
- A água tem um conjunto próprio de transição (`python tools/build_water.py <sheet>`):
  lago 3x3, cantos internos (espelhados) e transições funda→rasa geradas por código (ids 32–63).
- Os mapas são desenhados em texto em `tools/generate_placeholder_assets.py` (`MAPS`) e convertidos em `.tmx`
  por `python tools/build_maps.py`: autotile por 8 vizinhos (bordas e cantos do lago, pontes, estradas H/V/
  cruzamento, variações de grama), rios de 1 casa são alargados para 2 (sem tocar nas casas de unidades) e uma
  camada **invisível `terrain`** guarda o terreno canônico de cada casa — a jogabilidade segue o desenho, não o tile.

## Editar mapas no Tiled

Abra `maps/test_battle.tmx` no Tiled. Cada tile do tileset `maps/terrain.tsx` tem a
propriedade `terrain` (plain, forest, ...). Mantenha *Tile Layer Format = CSV*.
Para recriar os mapas e o tileset provisório: `.venv/bin/python tools/generate_placeholder_assets.py`.

## Criar uma batalha nova

1. Desenhe o mapa no Tiled usando `maps/terrain.tsx` e salve em `maps/`.
2. Crie `data/battles/<id>.json` (copie `battle_02.json`): mapa, objetivo, `joins`, `start_positions`, `enemies`.
3. Aponte o `next` da batalha anterior para o novo `id`.
4. Rode `.venv/bin/python tools/autoplay.py 50` para medir a dificuldade.

## Balanceamento

`.venv/bin/python tools/balance_report.py` simula duelos e magias e mostra golpes para derrotar, acerto e dano.
`.venv/bin/python tools/autoplay.py 50` joga 50 batalhas IA × IA e mostra vitórias, rodadas e ações.

## Estrutura

```
core/          Python puro — regras do jogo (sem pygame)
  terrain/     Engine 1: terrenos, grid, alcance de movimento, leitor .tmx
  characters/  Engine 2: atributos, classes, evolução, equipamento, save/load
  combat/      Engine 3: alcance, previsão, ataque, magias, aura, XP
  turns/       Engine 4: ordem de turnos, IA, controlador da batalha
  events/      Engine 5: objetivos, campanha, save/load
  town/        Engine 6: inventário do grupo, lojas, ferreiro (aprimorar/reforjar)
presentation/  pygame-ce — título, cidade, tela de equipar, cena de batalha, tela lateral, HUD, sprites
data/          JSON: terrains, classes, items, spells, campaign, battles/<id>.json
maps/          Mapas do Tiled (.tmx / .tsx)
assets/        Tilesets, sprites, fundos, música e efeitos do capítulo 1
saves/         Saves do jogo (criada ao jogar)
tests/         pytest
tools/         Scripts utilitários
```

## Licença

Código sob a [licença MIT](LICENSE). A arte, a música e os textos da demo acompanham o repositório para que ela possa
ser jogada; o conteúdo dos capítulos 2 a 5 não faz parte deste repositório.
