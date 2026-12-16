# Estufa Digital Final 1.4 — calibração de Pick Up

## Atualizar a Final 1.3 existente

Feche o Godot, encerre a missão em curso e execute na pasta do projeto:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_4.zip -d .
bash tasks.sh calibrate
bash tasks.sh up greenhouse
bash tasks.sh godot
```

O patch não sobrescreve `.env`, `config.yaml`, mapas nem volumes. O comando `calibrate` altera exclusivamente os offsets e a inclinação da câmera no YAML existente, usando Python/PyYAML da imagem CPU já instalada (sem GPU ou Python do host). Faz uma cópia inicial `config.yaml.before-calibration`; regrava o YAML e pode remover comentários, mas preserva os valores das outras chaves. O comando `up` reconstruirá as camadas modificadas; a imagem base do ManiSkill é reutilizada. A simulação reinicia e os objetos retornam às posições iniciais. Para instalar do zero, use o ZIP completo e o Quickstart do README principal; o YAML já contém os novos valores.

## Configuração e distância

```yaml
robot:
  navigation:
    work_forward_offset_m:
      greenhouse: 0.22
      greenhouse-friendly: 0.12
groot:
  cameras:
    head_pitch_down_deg:
      greenhouse: 0.0
      greenhouse-friendly: 0.0
```

Edite somente as chaves indicadas, não substitua os blocos inteiros. O avanço é total em relação ao mapa original (não acumulativo). A distância horizontal nominal entre o centro da base e o centro do alvo passa de 0,72 para 0,60 m na principal e de 0,67 para 0,60 m na amigável. A margem entre o centro da base e a borda da bancada principal é aproximadamente 0,27 m; não equivale a folga real da carcaça. Os testes numéricos não garantem ausência de colisão física. Mantém-se a navegação diferencial e a verificação de contatos existente. O offset aceito é -0,20 a 0,25 m; não desative os contatos para avançar mais.

## Homologação

1. Ir à mesa 1, fileira 1, sem objeto na garra. Conferir a aproximação e se não houve erro de contato. Pressionar **Ver câmera VLA** (não a câmera da garra). Confirmar que o cilindro está visível.
2. Executar Manutenção · Pick Up; repetir em uma mesa do lado oposto. Conferir agarramento e elevação reais.
3. Se ocorrer contato durante navegação, diminuir a aproximação: `bash tasks.sh calibrate --main 0.18`; depois `bash tasks.sh reload simulation` e testar novamente.
4. Se o cilindro estiver perto da borda inferior da imagem principal, experimentar inclinação adicional de 8°:

```bash
bash tasks.sh calibrate --main 0.22 --pitch 8
bash tasks.sh reload simulation
```

O comando sempre define todos os quatro parâmetros de calibração, com defaults 0,22 m, 0,12 m, 0° e 0° respectivamente; informe explicitamente valores diferentes que deseje preservar. Opções `--friendly` e `--friendly-pitch` ajustam a estufa amigável. `--pitch 0` retorna à perspectiva original. O intervalo angular permitido é 0–15°. A rotação local altera somente a câmera RGB existente, não as juntas, FOV, resolução ou posição do sensor. O mundo `reference` não sofre alteração de perspectiva. Testar a distância primeiro evita misturar duas mudanças na distribuição de observações.

## Diagnóstico

```bash
bash tasks.sh logs simulation
```

Buscar `Work calibration`, `Work pose reached` e `VLA initial observation`. Os logs e o evento `start` em `results/vla_<mission_id>.jsonl` incluem a pose real da base, posição real do objeto, distância horizontal e, quando disponível, projeção aproximada do centro do alvo no frame 320×256. A projeção não garante visibilidade (oclusão possível). A câmera diagnóstica da garra continua separada; o Fractal de uma entrada não utiliza essa segunda imagem. O botão **Ver câmera VLA** retorna à perspectiva principal. Não foi implementada assistência de agarramento com coordenadas privilegiadas nem alteração do controlador VLA.

## Testes e limites

63 testes integrados e 18 do baseline executados localmente; 48 poses verificadas numericamente. A rotação e a atualização do YAML foram testadas com mocks/configurações reais. A execução do SAPIEN/Godot/GR00T, a folga física e a taxa de sucesso permanecem pendentes de homologação. A mudança opcional de câmera pode melhorar ou piorar a política pré-treinada.
