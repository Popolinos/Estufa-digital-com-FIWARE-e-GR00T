# Final 1.5.2 — Estufa de três culturas e painel recolhível

## Atualizar a Final 1.5.1

Feche o Godot e encerre a missão atual. Na pasta do projeto:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_5_2.zip -d .
bash tasks.sh fruit-config
bash tasks.sh up greenhouse-fruit
bash tasks.sh godot
```

O patch não inclui `.env` nem `config.yaml`. `fruit-config` adiciona a escala da berinjela sem substituir os valores atuais de maçã/banana, câmera, aproximação e servidor GR00T. O mapa do cenário de frutas será atualizado. `up` reconstrói as camadas alteradas, aproveitando a imagem base do ManiSkill. A simulação é reiniciada. Para instalação do zero, use o ZIP completo e o README principal.

## Interface

O botão **− Status / log** recolhe as métricas e o histórico de eventos abaixo da visualização. A última mensagem permanece visível, e a cena 3D ganha espaço. Pressione **+ Status / log** para expandir. Os dados continuam sendo atualizados enquanto o painel está recolhido. O botão Painel (lateral) permanece independente.

## Culturas e destinos

| Mesa | Cultura | Alvos |
|---|---|---:|
| 1 e 2 | Maçã | 8 |
| 3 e 6 | Berinjela | 8 |
| 4 e 5 | Banana | 8 |

Os setores, 18 dispositivos ambientais e 24 pontos de coleta permanecem. O mapa e as plantas decorativas acompanham a cultura. A estufa normal, amigável e de referência permanecem disponíveis.

Selecione **Classificação de frutas** no destino. Os recipientes são:

- Maçãs (vermelho): mesa 7, fileira 1.
- Bananas (amarelo): mesa 7, fileira 2.
- Berinjelas (roxo): mesa 7, fileira 3, na bancada de ferramentas do lado oposto do corredor (a caixa de ferramentas anterior foi removida apenas deste mundo).

As duas bancadas de classificação têm superfície a 0,95 m, igual às faixas de manipulação dos canteiros (antes, 0,80 m). Os fundos internos dos recipientes estão a 0,974 m e as bordas a 1,06 m. Todos têm paredes e fundo físicos e uma marcação de estacionamento correspondente. O critério de deposição exige soltura da fruta correta com seu centro no recipiente adequado, confirmada por passos consecutivos; não é uma verificação volumétrica de toda a fruta.

## Instruções GR00T

O botão Manutenção · Pick Up usa a cultura da mesa como fonte de verdade, inclusive em missões automáticas:

- `Pick up the apple from the table`
- `Pick up the banana from the table`
- `Pick up the eggplant from the table`

Para deposição, navegue até o recipiente correto e use **Executar VLA**. Sugestões: `Place the apple in the red bin`, `Place the banana in the yellow bin`, `Place the eggplant in the purple bin`. A caixa de instrução livre continua editável para Executar VLA. A manutenção continua sendo uma única coleta; não inicia entrega automaticamente.

## Escalas

Na seção existente do YAML (não duplique chaves):

```yaml
robot:
  scene:
    fruit_scale:
      apple: 1.2
      banana: 1.2
      eggplant: 1.2
```

Cada valor aceita 0,5 a 2,0. A banana foi remodelada como uma única fruta curvada com espessura variável, pontas distintas e leve faceteamento longitudinal. É uma aproximação procedural de aparência natural; não foi identificada a malha exata usada nas demonstrações Fractal. A berinjela tem corpo roxo e cálice/cabinho verdes. Os corpos das frutas usam malhas visual e física com a mesma escala e correção da altura inicial. Detalhes de ponta/cabinho são somente visuais. A malha de colisão do SAPIEN pode ser convexificada, portanto não reproduz todos os detalhes da concavidade da banana.

Após mudar apenas as escalas:

```bash
bash tasks.sh reload simulation
```

Não precisa reconstruir o Docker para alterar apenas o YAML. O reload reinicia o mundo.

## Testes

```bash
bash tasks.sh test
bash tasks.sh ui-check
bash tasks.sh check-scene
```

Testes locais: 90 integrados e 18 baseline aprovados (108 no total). A verificação Godot inclui agora recolher/expandir status e selecionar o recipiente de berinjela; não foi executada aqui, pois o Godot não está instalado no ambiente de desenvolvimento. A execução real SAPIEN/GR00T também está pendente. Verifique visibilidade, alcance, contatos e sucesso real de coleta/entrega das três culturas. Não foram alterados câmera, controladores, política ou calibração existente.
