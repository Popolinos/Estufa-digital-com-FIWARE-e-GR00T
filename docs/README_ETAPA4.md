# Estufa Digital — Etapa 4/5

Central de operação Godot + simulação ManiSkill + IoT/FIWARE. A GR00T N1.7 continua externa. Esta entrega contém o código acumulado das etapas 1–4; a homologação e documentação final pertencem à etapa 5.

## Instalação do zero (Ubuntu)

Pré-requisitos: Docker Engine/Compose, driver NVIDIA e NVIDIA Container Toolkit, GR00T compatível já em execução e **Godot 4.7 desktop** (mesma versão declarada no Stack 1). Não é necessário Python no host. Se o executável Godot não estiver no PATH, indique seu caminho em `.env`, campo `GODOT_BIN=/caminho/para/Godot`.

1. Extraia o ZIP em uma pasta nova. Pare os stacks anteriores para liberar as portas (`bash tasks.sh down` na pasta antiga, sem `--volumes`).
2. Na nova pasta, execute `bash tasks.sh setup`. Confirme em `config.yaml` o host/porta da GR00T que já funcionava (`groot.server.host`, `port`). Se necessário, indique `GODOT_BIN` em `.env`.
3. Execute:

```bash
bash tasks.sh up
bash tasks.sh godot
```

O primeiro comando inicia o backend; o segundo abre a aplicação desktop. A janela conecta automaticamente; aguarde o estado ONLINE e a importação da cena. O Godot não precisa ser iniciado pelo editor. O perfil conservador é padrão. Para abrir em outro terminal, use o mesmo comando `godot`. Não execute duas interfaces de operação simultaneamente.

### Reaproveitar a instalação anterior

Para manter dados e credenciais FIWARE da Etapa 3, antes de `setup`, copie o `.env` antigo para a nova pasta **depois de parar/remover os containers antigos**. Preserve `COMPOSE_PROJECT_NAME` e todas as senhas; `setup` acrescenta `OPERATOR_TOKEN` se ausente. Sem essa cópia, os volumes da Etapa 4 são novos. Reaplique os ajustes locais de `config.yaml` (não substitua o novo YAML inteiro pelo antigo).

Se já tem a imagem `estufa-maniskill:v1.4`, após `setup` pode usar:

```bash
bash tasks.sh reuse-sim estufa-maniskill:v1.4
bash tasks.sh up
```

Se a imagem `estufa-digital/maniskill:stage2` já existe, `up` a reutiliza automaticamente. A imagem integrada stage4 é reconstruída com os módulos novos, sem refazer o build pesado da base. Se ainda não existe, o build baixa dependências e assets. `GROOT_REF=main` é a revisão original não fixada dos anexos; fixe a revisão conhecida do servidor quando disponível.

## Mundos e operação diária

| Comando | Função |
|---|---|
| `bash tasks.sh up greenhouse` | Estufa principal |
| `bash tasks.sh up greenhouse-friendly` | Estufa simplificada |
| `bash tasks.sh up reference` | Referência oficial |
| `bash tasks.sh godot` | Abrir central de operação |
| `bash tasks.sh ps` | Estado dos serviços |
| `bash tasks.sh logs gateway` | Logs da ponte Godot |
| `bash tasks.sh logs simulation` | Logs do ManiSkill |
| `bash tasks.sh stop` | Parar serviços (feche o Godot também) |
| `bash tasks.sh resume` | Retomar serviços |
| `bash tasks.sh down` | Remover containers, preservando dados |
| `bash tasks.sh delete --yes` | Remover containers e volumes do projeto; irreversível |

O comando `delete` não apaga a instalação externa da GR00T, Godot, imagens de origem etiquetadas ou a pasta `results`. Para remover os arquivos restantes, exclua a pasta do projeto conscientemente após fazer backup. Para remover imagens específicas, verifique `docker images estufa-digital/*` antes de usar `docker image rm`; não use prune global.

Apenas um mundo físico por vez. Para mudar o mundo, execute `up` com o nome desejado. O Godot reconecta e carrega o novo GLB. O perfil `reference` não possui mesas; use comandos VLA compatíveis (não `goto` ou `pick` de manutenção da estufa). `bash tasks.sh baseline greenhouse` mantém a interface web antiga para diagnóstico isolado (porta 9999), parando a integração; para retornar, `bash tasks.sh up greenhouse`.

## Usar o Godot

- **Operação:** selecione uma mesa/fileira (dropdown ou anel 3D); `Ir ao alvo`, `Manutenção · Pick Up`, `Executar VLA`, `Home`, poses do braço, garra, pausar/retomar/abortar. Pick Up verifica agarramento/elevação e pose de transporte. Não há entrega em outra mesa.
- **Câmera livre:** botão esquerdo orbita; direito arrasta; scroll aproxima; botões visão geral, seguir robô e focar alvo. A câmera RGB original da GR00T não é movida. O preview é o último frame observado, não uma nova renderização a cada frame do Godot.
- **Ambiente:** 18 dispositivos, 6 setores independentes, comandos ON/OFF, clima, escala do relógio, injeção de falhas. A cor/efeitos representam o estado reportado, não uma comprovação física. Os comandos manuais de atuadores têm prioridade temporária conforme YAML.
- **Alertas:** selecionar, focar setor, reconhecer, solicitar inspeção ou manutenção. A inspeção registra evidência JPG, acessível na última missão. Uma coleta não resolve a anomalia ambiental automaticamente.
- **Regras:** ler/editar/criar regra via formulário JSON validado e salvar no Orion. Para desabilitar uma regra, use `enabled:false`. Não execute o Godot antigo (seu motor de regras duplicaria o backend).
- **Histórico:** consultar série do Cygnus/MySQL sob demanda; séries numéricas em gráfico e estados em lista. O banco precisa ter recebido amostras.

### Autonomia

Na aba **Regras**, `Ler automação` e `Salvar automação` permitem editar a autorização por tipo ou por identificador exato da regra. Exemplo:

```json
{
  "auto_inspection": true,
  "auto_pick": true,
  "automatic_by_rule": {
    "effect": "pick",
    "effect:vent001": "inspect",
    "packet_loss": "inspect",
    "frozen": "inspect",
    "noise": "manual"
  }
}
```

A configuração é persistida em `DigitalTwin.robotAutomation` no Orion e substitui os defaults YAML. Aguarde `rules.definition_refresh_s` para a releitura. Depois selecione **Autônomo** na aba Operação e aplique o modo. Para desabilitar, volte ao modo Manual; as autorizações podem continuar salvas. Uma tentativa por alerta; a garra ocupada impede outra coleta. A política não diagnostica imagens por conta própria.

## Desempenho

Em `config.yaml`, `visualization.profile` aceita `conservative`, `balanced`, `quality`. O perfil conservador limita a janela a 720p/30 FPS, sem MSAA/sombras, preview sob demanda. Os outros usam 1080p/60 FPS com qualidade maior. As metas não foram medidas. `scene_state_hz=20`, `robot_state_hz=10`, `policy_state_hz=2`; a física e a câmera 320×256 permanecem originais. Alterações no YAML exigem reiniciar os serviços afetados e reabrir o Godot, não rebuild.

A visão geral é renderizada pelo Godot; o SAPIEN exporta a malha uma vez por execução e não produz continuamente imagens JPEG da visão geral. O WebSocket recebe somente poses/eventos; a câmera RGB tem preview opcional. O GLB agrupa primitivas por material/ator. As cores são aproximadas; texturas, overlays do benchmark e alguns tipos de malha podem não ser exportados. O rodapé mostra avisos e taxas medidas; `RTF=0` é esperado quando a física aguarda inferência ou permanece ociosa.

## Diagnóstico e homologação

```bash
bash tasks.sh doctor
bash tasks.sh check-groot
bash tasks.sh test
bash tasks.sh ui-check
```

`doctor` inclui agora `libxext6` e dependências gráficas que faltavam. `ui-check` roda o Godot headless e testa a construção da UI, a conversão de coordenadas e o carregamento de um GLB sintético (não é o cenário real). `test` executa os testes Python. Para `check-iot`, pare a simulação primeiro e mantenha somente a infraestrutura, pois o teste publica amostras artificiais.

Se a porta 1883 estiver ocupada, pare o projeto antigo ou altere `MQTT_PORT` em `.env`; não mude a porta MQTT interna. A porta local do gateway é 8765 (`GATEWAY_PORT`). Todos os serviços publicados permanecem em loopback. O token da interface é carregado por `tasks.sh godot`, sem gravar credenciais MQTT no projeto Godot.

Se `Cena física ainda indisponível`, confira `bash tasks.sh logs simulation` e `results/scene_manifest.json`. Se houver avisos de exportação, o arquivo lista as geometrias afetadas. Se a câmera ficar vazia, verifique se existe `results/preview_<run_id>.jpg`. Não é necessário reconstruir a instalação da GR00T para corrigir a interface.

Fechar o Godot interrompe a renovação da lease do operador (por padrão 5 s); as missões manuais serão interrompidas na próxima fronteira segura. Missões autônomas não dependem dessa lease. Não use o CLI para comandar o robô simultaneamente com o Godot, pois ambos compartilham a identidade `godot`. Os comandos CLI da Etapa 3 continuam disponíveis; consulte `docs/README_ETAPA3.md` para exemplos.

**Validação local disponível nesta entrega:** 39 testes Python, inclusive mocks WebSocket/MQTT, GLB e contratos; sintaxe Python e Bash. Godot, Docker, SAPIEN/Vulkan, MQTT real, Orion e GR00T reais não puderam ser executados no ambiente de desenvolvimento. A homologação completa permanece pendente.
