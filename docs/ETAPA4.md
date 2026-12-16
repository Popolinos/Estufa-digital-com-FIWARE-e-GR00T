# Etapa 4 — Godot, gateway e visualização

## Arquitetura

```mermaid
flowchart LR
  S[ManiSkill / SAPIEN] -->|GLB + manifesto uma vez por run| F[results]
  S -->|poses 20 Hz / telemetria| M[MQTT]
  S -->|RGB já observado| P[Preview JPEG assíncrono]
  P --> F
  M <-->|eventos / comandos / lease| G[Gateway FastAPI + WebSocket]
  F -->|HTTP autenticado sob demanda| G
  G <-->|regras e automação| O[Orion NGSI v2]
  H[Cygnus / MySQL / histórico] --> G
  G <-->|eventos e comandos| D[Godot desktop]
  S <-->|contrato original| V[GR00T externa]
```

A transformação espacial é `(x,y,z) -> (x,z,-y)`. Quaternion SAPIEN `wxyz` vira `xyzw = (x,z,-y,w)` após a mudança de base. O GLB armazena vértices no referencial local do ator já convertido; o Godot interpola os transforms recebidos na mesma base. Os IDs são os nomes reais dos atores/links, mapeados para nomes únicos GLB. Os ângulos articulares permanecem no contrato MQTT. Não existe segunda física no Godot.

## Nós Godot

```
EstufaDigital (Control, main.gd)
  MarginContainer / VBox
    Header
    HBox
      SubViewportContainer
        SubViewport (world próprio)
          World (world.gd)
            WorldEnvironment
            DirectionalLight3D
            Camera3D
            SceneRoot (GLTFDocument)
            Markers / Effects
      PanelContainer / TabContainer
        Operação / Ambiente / Alertas / Regras / Histórico
    EventLog
  Client (client.gd)
```

O arquivo `main.tscn` é a raiz; a árvore é criada em GDScript. `history_plot.gd` desenha séries numéricas; `smoke.gd` valida a cena e a importação GLB sintética. O GLB não é distribuído com assets de terceiros: é exportado no runtime dos assets já instalados pelo Stack 2.

## Contrato da ponte

MQTT original permanece intacto; o gateway usa as credenciais `gateway`, as ACL existentes e os JSON Schemas. WebSocket `/ws` com `Authorization: Bearer <OPERATOR_TOKEN>` aceita um operador. Cliente envia `{"type":"heartbeat"}` e `{"type":"command","command_id":"<uuid>","op":"goto","params":{"target":{"table":1,"row":2}}}`. O gateway preenche envelope, run, sequência, timestamps e validade; publica lease e comando com QoS 1. Respostas `health`, `submitted`, `error` e `event` (topic relativo + payload original). `submitted` só confirma encaminhamento ao MQTT, não execução. ACK real vem do robô; UI mede tempo até primeiro ACK. Timeout não implica que o comando não executou. Não reenvia comandos automaticamente.

Latest-only por tópico para telemetria; fila limitada para ACK e transições de missão/alerta; overflow fecha conexão para não mascarar perda. Retained antigos filtrados pelo run; sessão expirada não renova lease. O Godot é um cliente desktop local, não servidor público.

HTTP autenticado: `/config`, `/scene`, `/scene/{run}.glb`, `/preview`, `/inspection/{name}`, `/rules` GET/PUT, `/automation` GET/PUT, `/history`. `/health` é diagnóstico local sem credencial. `robotAutomation` é atributo novo no `DigitalTwin` e usa os parâmetros anteriores como defaults. O serviço de regras faz a releitura no ciclo já existente; não depende do Godot aberto. Não altera os tópicos legados nem a semântica de `pick`.

## Otimização

- Eliminada a renderização contínua da visão geral no SAPIEN (já desativada na Etapa 3), agora substituída por GLB e poses no Godot.
- GLB binário, geometrias agrupadas por material/ator, materiais compartilhados; sem envio repetido de malhas. Exportação única durante inicialização. Não foi implementado instancing/LOD automático.
- Poses arredondadas a 6 casas decimais e quaternion a 7, mantendo nomes e schema; o ganho de payload depende da cena.
- Preview usa somente observações já produzidas pelo controlador, com cópia limitada e codificação JPEG em thread própria. O preview em modo ocioso mostra o último frame; não é stream de nova captura em tempo real.
- Perfil conservador, interpolação visual, renderização local; latência da GR00T e execução física continuam medidas separadamente.
- RTF mede tempo de física/tempo real observado; não é FPS. As metas 20 Hz/30–60 FPS e VRAM continuam estimativas, sem benchmark local.

## Testes e riscos

39 testes Python passaram localmente, incluindo todos os 29 da Etapa 3 e 10 novos de gateway, autorização, JSON Schema, deduplicação/lease, coalescência, transições de missão, conversão espacial, GLB e infraestrutura. Um leitor GLB independente (`trimesh`) abriu o fixture. Não houve execução do Godot; `ui-check` é fornecido para validar na máquina alvo. Docker, SAPIEN, driver Vulkan real, servidor GR00T e FIWARE também não foram executados neste ambiente. Não há garantia de compatibilidade do exporter com todas as malhas de SAPIEN 2; avisos são registrados no manifesto. A geometria física, lógica de controle, câmera e mapa originais não são alterados. Texturas/overlays são omitidos da visão geral Godot, sem afetar a entrada da VLA. Iluminação visual, partículas de vento/irrigação e sombreamento no Godot são indicadores do estado reportado, não simulação física extra. A interface usa JSON para edição avançada de regras; não é o editor formulário completo antigo. História depende de dados reais no Cygnus. As funcionalidades de previsão ambiental pendentes da etapa 3 permanecem pendentes.

## ASSUMPTION

- A configuração da GR00T permanece `host.docker.internal:5555` como default (ajuste ao host já funcional). Não é containerizada.
- Godot 4.7 desktop é a versão declarada pelo projeto original; a disponibilidade do executável precisa ser confirmada.
- Um operador conectado por vez, no host Ubuntu; CLI e GUI não devem controlar simultaneamente.
- Exportação GLB limitada a 64 MiB por execução; texturas/overlays não exportados, materiais aproximados; primitivos esfera/cápsula usam trimesh já presente no ambiente ManiSkill, se disponíveis. Geometrias não exportáveis são listadas, não substituídas por uma estufa inventada.
- As regras de automação por anomalia salvas no Orion têm precedência sobre defaults YAML. `manual` desautoriza uma regra específica; modo manual impede missão automática.
- Câmera livre e efeitos existem apenas no Godot. Preview é amostrado a partir de frames já gerados, com leitura HTTP sob demanda.
- O usuário opera na mesma máquina; não há publicação de portas para LAN.

## Aceite local

1. `bash tasks.sh setup`, configurar GR00T e `bash tasks.sh up greenhouse`; conferir `ps`, `doctor` e logs.
2. `bash tasks.sh ui-check` e `bash tasks.sh godot`; verificar exportação sem avisos críticos, robô/mesas/objetos, FPS e coordenadas.
3. Selecionar mesa 1/fileira 2, iniciar `goto`, conferir ACK e posição. Testar Pick Up, pose transporte e garra; verificar que câmera da VLA não muda com câmera livre.
4. Injetar `packet_loss` em `solo004` com probabilidade 1; após a janela configurada conferir alerta, destaque do setor D, reconhecer e solicitar inspeção. Remover falha e aguardar resolução. Repetir para sensor congelado, ruído e atuador travado conforme docs da Etapa 3.
5. Testar modo autônomo com autorização `packet_loss: inspect`, modo manual e cancelamento durante inferência. Fechar UI durante missão manual e verificar parada na fronteira segura; não testar com objeto real/hardware.
6. Comparar RTF e latência da VLA com Godot aberto/fechado e os três perfis. Registrar FPS/VRAM com `nvidia-smi` durante a mesma missão. Não confundir taxa de poses com FPS.

Referências de API consultadas: documentação SAPIEN 2.2 de `RenderBody` e `RenderShape`, Godot `GLTFDocument`, `WebSocketPeer`, `ItemList`. Não houve download dos executáveis por falta de rede no ambiente.
