# Correção da interface Godot — Final 1.1

## Atualizar uma instalação existente (recomendado)

1. Feche apenas a janela do Godot. Deixe Docker e GR00T como estão.
2. No terminal, entre na pasta `Estufa_Digital` que contém `tasks.sh` e `godot/`. Faça backup dos arquivos alterados:

```bash
cp tasks.sh tasks.sh.bak
cp -a godot "godot.backup-$(date +%Y%m%d-%H%M%S)"
```

3. Extraia `Estufa_Digital_Patch_Godot.zip` nessa mesma pasta, sobrescrevendo os arquivos indicados. Exemplo, se baixou em Downloads:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Godot.zip -d .
```

A atualização não inclui `.env`, `config.yaml`, Compose ou dados persistentes. Não requer rebuild.

## Testar

```bash
bash tasks.sh ui-check
```

O teste offline verifica as cinco abas, dimensões do cabeçalho e viewport, painel recolhível, escala em janelas de 1280×720 e 960×540, transformação de coordenadas e GLB sintético. Resultado esperado: `Godot UI layout and GLB smoke passed`. Se falhar, envie a saída integral do terminal.

```bash
bash tasks.sh godot
```

Se o Godot não for encontrado, configure `GODOT_BIN` em `.env` para o arquivo executável (não a pasta). O caminho que já funcionou continua válido. `tasks.sh` resolve automaticamente o caminho do projeto a partir da própria pasta.

Se a interface aparecer, mas não houver estufa, execute:

```bash
bash tasks.sh check-stack
bash tasks.sh logs gateway
bash tasks.sh logs simulation
```

Caso ainda haja desconfiguração, feche a interface e abra em modo offline:

```bash
bash tasks.sh godot -- --ui-offline
```

Nesse modo devem aparecer o cabeçalho, a área 3D com mensagem de teste, o painel com cinco abas e o rodapé, sem enviar comandos ao robô. Não se espera uma estufa renderizada no modo offline.

## Alterações

- Rótulos curtos sem quebra de linha, largura mínima do cabeçalho e painel lateral de 420 unidades lógicas. Textos longos mantêm quebra de linha em áreas roláveis.
- Canvas lógico de 1280×720 com proporção preservada; janela limitada à área útil disponível.
- Área 3D independente do cabeçalho; mensagem explícita enquanto o GLB ainda não chegou.
- Melhor diagnóstico do caminho do executável; teste offline sem dependência do broker.
- Sem alterações no backend, no contrato da VLA ou nas configurações do simulador.

## Validação

61 testes Python (43 integrados e 18 baseline) aprovados após as alterações, sintaxe Bash e resolução do executável testadas com stub. Godot não está disponível no ambiente de desenvolvimento e o download está bloqueado. A execução do teste visual/headless e o carregamento real do GLB devem ser confirmados no Ubuntu. A causa do defeito visual é uma hipótese fortemente compatível com o print e o código original, não um diagnóstico reproduzido na engine.
