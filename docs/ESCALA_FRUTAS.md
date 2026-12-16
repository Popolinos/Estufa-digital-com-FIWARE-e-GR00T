# Final 1.5.1 — Escala das frutas

## Atualizar a Final 1.5

Feche o Godot e encerre qualquer missão. Na pasta atual do projeto:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_5_1.zip -d .
bash tasks.sh fruit-config
```

O patch é incremental sobre a Final 1.5. Ele não substitui o `config.yaml`, `.env` ou os mapas. O comando `fruit-config` acrescenta os valores faltantes sem sobrescrever a calibração, o servidor GR00T ou escalas já configuradas.

Edite a seção existente `robot.scene` no `config.yaml` (não duplique as chaves):

```yaml
robot:
  scene:
    fruit_scale:
      apple: 1.2
      banana: 1.2
```

Para aplicar a atualização de código pela primeira vez:

```bash
bash tasks.sh up greenhouse-fruit
bash tasks.sh godot
```

A imagem base do ManiSkill é reaproveitada quando disponível. Para instalação do zero, use o ZIP completo e siga o README principal.

## Alterações posteriores

| Escala | Maçã (diâmetro aproximado) | Banana (comprimento aproximado) |
|---|---:|---:|
| 1.0 | 6 cm | 11,8 cm |
| 1.2 (padrão) | 7,2 cm | 14,2 cm |
| 1.3 | 7,8 cm | 15,3 cm |
| 1.5 | 9 cm | 17,7 cm |

Os valores são fatores lineares uniformes e independentes, entre 0.5 e 2.0. Somente as frutas manipuláveis do cenário `greenhouse-fruit` são alteradas. Os frutos decorativos nas plantas e os demais mundos permanecem iguais.

Salve o YAML e execute:

```bash
bash tasks.sh reload simulation
```

Não é necessário rebuild após modificar apenas os valores do YAML. O comando reinicia o mundo, os objetos e o robô; aguarde o carregamento da nova cena no Godot.

A mesma escala é aplicada à malha visual, colisão e detalhe do cabinho da maçã. A posição vertical inicial é corrigida pelos limites reais da malha para preservar a folga original em relação à superfície. As coordenadas X/Y e os mapas não mudam. A densidade permanece a mesma e, portanto, a massa cresce aproximadamente com o cubo do fator de escala. Não foram alterados a câmera, os controladores ou a retenção assistida.

## Validação

84 testes integrados e 18 do baseline aprovados localmente (102 no total). Novos testes verificam escala visual e física, posição vertical, validação de valores, independência das frutas e preservação do YAML. A renderização e os agarramentos no SAPIEN/GR00T reais não foram executados aqui. O intervalo aceito pelo YAML não é uma garantia de alcance da garra: comece com 1.2; frutas maiores podem ultrapassar a abertura da garra ou dificultar a deposição nos recipientes existentes.
