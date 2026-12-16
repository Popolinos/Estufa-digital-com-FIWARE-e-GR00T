# Final 1.5 — Estufa de frutas

Novo mundo integrado `greenhouse-fruit`. Os mundos `greenhouse`, `greenhouse-friendly` e `reference` continuam disponíveis. Apenas uma simulação é executada por vez. A GR00T externa, a física, os controladores, a retenção assistida e os 18 dispositivos IoT continuam com o mesmo contrato.

## Atualizar a Final 1.4 sem perder configurações

Feche o Godot e encerre as missões. Na pasta atual do projeto:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_5.zip -d .
bash tasks.sh fruit-config
bash tasks.sh up greenhouse-fruit
bash tasks.sh godot
```

O patch não substitui `config.yaml`, `.env` nem bancos. `fruit-config` adiciona somente as chaves do novo cenário, herda aproximação e inclinação da câmera da estufa principal e salva `config.yaml.before-fruit` na primeira execução. É idempotente. O build copia as novas malhas e os módulos para a imagem integrada, reaproveitando a imagem base do ManiSkill. Não é preciso reinstalar a GR00T.

## Instalação do zero

Extraia `Estufa_Digital_Final_1_5.zip`. Pare o projeto antigo na pasta antiga (`bash tasks.sh down`), sem excluir volumes. Na nova pasta `Estufa_Digital` execute `bash tasks.sh setup`, configure o endereço do servidor em `config.yaml` e o executável do Godot em `.env`, se necessário. Depois:

```bash
bash tasks.sh up greenhouse-fruit
bash tasks.sh godot
```

Em uma instalação nova o YAML já inclui o novo mundo. Consulte o README principal para reaproveitar dados/credenciais anteriores com segurança.

## Mundo

- Mesas 1, 2, 3: maçãs vermelhas (12 unidades) e macieiras anãs estilizadas ao fundo.
- Mesas 4, 5, 6: bananas amarelas (12 unidades) e bananeiras estilizadas ao fundo.
- As frutas são corpos dinâmicos com massa, atrito e colisão; malhas procedurais fechadas de aproximadamente 6 cm de diâmetro (maçã) e 12 cm de comprimento (banana). A colisão da banana é aproximada por malha convexa. As plantas de fundo são visuais, como na estufa normal.
- As posições de coleta e as bancadas da estufa original são preservadas. Os objetos ficam alinhados às 24 fileiras do corredor.
- A bancada de classificação existente (extremidade do setor C, coordenadas de mundo x≈4,55 m, y≈−2,10 m) deixa de ter a balança e os dois caixotes antigos nesse mundo. Em seu lugar há dois recipientes abertos e fixos, com paredes e fundo físicos: vermelho para maçãs e amarelo para bananas. Os pontos de parada são marcados no chão; o Godot exibe a identificação dos recipientes e os alvos selecionáveis. A bancada de ferramentas é preservada.
- A estação usa o endereço reservado `table: 7`, `row: 1` (maçãs) ou `row: 2` (bananas), apenas no cenário de frutas. Ela não é um sétimo setor ambiental. Pick Up e inspeção ambiental continuam restritos às mesas 1–6.

## Operação manual

1. Selecione mesa 1, fileira 1. O Godot sugere `Pick up the apple`. Pressione **Manutenção · Pick Up** para navegar, coletar e elevar.
2. Após a confirmação de agarramento, selecione **Classificação de frutas → Maçãs · vermelho** e pressione **Ir ao alvo**. A retenção assistida permanece habilitada no transporte conforme o YAML.
3. Com a fruta ainda segurada, use **Executar VLA** com `Place the apple in the red bin`. O critério de conclusão exige a fruta correta liberada, com o centro dentro do recipiente e abaixo da borda, durante os passos de confirmação. Apenas abrir a garra fora do recipiente não é considerado sucesso dessa tarefa VLA.
4. Repita em uma mesa 4–6 com `Pick up the banana` e **Bananas · amarelo**. A VLA para deposição exige uma fruta correspondente ao recipiente e recusa uma fruta diferente. É possível usar a garra manual independentemente, mas isso não comprova uma tarefa de classificação.

A manutenção autônoma existente continua sendo uma única coleta por missão; agora escolhe a instrução da fruta conforme o setor. Não foi acrescentado um ciclo autônomo completo de colheita e classificação. O operador pode comandar a entrega separadamente.

## Ajustar distância e câmera

No `config.yaml`, preserve o restante das configurações e edite somente os valores correspondentes ao cenário:

```yaml
robot:
  navigation:
    work_forward_offset_m:
      greenhouse-fruit: 0.22
groot:
  cameras:
    head_pitch_down_deg:
      greenhouse-fruit: 8.0
```

O exemplo é opcional: a atualização herda inicialmente o valor já calibrado da estufa principal. A aproximação de coleta acima representa 22 cm a partir do mapa original (distância horizontal nominal de 60 cm do centro da base à fruta). Os dois destinos de classificação têm poses próprias, não recebem esse offset. A câmera principal mantém a resolução e o contrato originais. A câmera experimental da garra não é adicionada automaticamente à entrada do checkpoint. Após editar o YAML, encerre a missão e execute:

```bash
bash tasks.sh reload simulation
```

Isso reinicia a cena, frutas e robô. A calibração das poses é geométrica; contatos, alcance e campo de visão precisam de homologação real.

## Trocar mundo / manutenção

```bash
bash tasks.sh up greenhouse
bash tasks.sh up greenhouse-friendly
bash tasks.sh up reference
```

Execute somente o comando do mundo desejado. O novo cenário usa o caminho integrado Godot, não o modo legado `baseline`/`smoke` independente.

```bash
bash tasks.sh check-scene
bash tasks.sh check-stack
bash tasks.sh ui-check
bash tasks.sh test
bash tasks.sh logs simulation
bash tasks.sh stop
# Retomar:
bash tasks.sh resume
# Remover containers, preservando volumes:
bash tasks.sh down
# Excluir dados e containers do projeto (irreversível):
# bash tasks.sh delete --yes
```

## Validação e limitações

Testes locais: 72 integrados + 18 baseline, total 90 aprovados. Malhas fechadas, winding consistente, volume positivo, 24 frutas dinâmicas com colisões no mock, dois recipientes abertos com colisões, preservação da estufa normal, contrato MQTT, rotas diferenciais, restrições da classificação e migração do YAML. Não foi possível executar Docker, Godot, SAPIEN ou inferência GR00T neste ambiente. A taxa de sucesso do checkpoint para maçãs/bananas e deposição não é conhecida neste mundo; as dimensões e posições são escolhas de projeto para homologação. O verificador de deposição utiliza o centro geométrico da fruta (não testa a contenção de toda a sua malha). Não há novos modelos ou dependências externas de frutas, as malhas estão incluídas.
