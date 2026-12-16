# Arquitetura do sistema

## Visão de componentes

```mermaid
flowchart LR
  subgraph Sim["Ambiente simulado"]
    P["Estufa + ESP32 emulada"]
    R["Robô e gerenciador de missão"]
    C["Renderização / câmera"]
  end
  M["Mosquitto MQTT"]
  I["IoT Agent JSON"]
  O["Orion NGSI-v2"]
  H["Cygnus"]
  DB[("MySQL histórico")]
  MD[("MongoDB contexto")]
  Q["Regras e diagnóstico"]
  G["Gateway HTTP / WS"]
  U["Godot: operador"]
  V["GR00T N1.7"]
  P <-->|attrs / cmd| M
  M <--> I
  I <--> O
  O --> MD
  O --> H --> DB
  M --> Q
  Q -->|alerta / ordem| M
  M <--> R
  R <-->|estado / ACK| M
  C --> R
  R <-->|observação, instrução / ações| V
  M <--> G
  O <--> G
  G <-->|estado / comandos| U
```

A via de contexto FIWARE mantém o estado corrente e o histórico. O tráfego operacional versionado possui identidade de execução, sequência e tempos. O detector pode reagir à ausência de amostras sem depender de uma leitura nova no Orion. O executor tem admissão independente para rejeitar comandos inválidos ou concorrentes.

| Módulo | Responsabilidade | Implementação |
| --- | --- | --- |
| Planta e robô | Estado ambiental, falhas injetáveis, física, navegação, observação e ações | `simulation/`, `unified/` |
| Contratos | Tópicos, formato de mensagem, tipos e identificadores | `contracts/` |
| FIWARE | Provisionamento, entidades, notificações e histórico | `infrastructure/` |
| Regras | Diagnóstico, autorização de automação, publicação de ordem | `unified/rules.py` |
| Interface | HTTP/WebSocket, autenticação, estado, GLB, snapshots | `gateway/`, `godot/` |
| Política VLA | Inferência baseada em imagem, estado e linguagem | `groot/serve.py`, cliente em `simulation/` |
| Avaliação | Planejamento, execução isolada, dados por tentativa e agregação | `experiments/` |

## Cenário de intervenção

1. A planta publica amostras periódicas de sensores em MQTT.
2. A regra identifica perda de telemetria e abre alerta.
3. Se a automação está habilitada para a condição, publica a ordem com alvo e identificador.
4. O gerenciador admite, navega até a bancada e prepara a câmera do robô.
5. O VLA recebe a observação e a instrução específica da fruta; suas ações seguem ao simulador.
6. O executor verifica contato/elevação da fruta e conclui ou encerra por limite.
7. O gateway recebe estados e imagem de inspeção quando disponível, exibindo a evidência.

A visualização Godot é representação do simulador; não é o motor de física que executa o VLA. Sem modelo, as funções IoT e de visualização ainda podem ser examinadas. Os limites da abordagem estão no artigo.

## Implantação

`docker-compose.yml` usa rede interna para o fluxo de aplicação. Somente interfaces locais selecionadas são publicadas em loopback. O GR00T gerenciado e o cliente compartilham uma rede Docker VLA dedicada, sem publicar a porta da política no host. O Godot roda no desktop do usuário. Serviços de persistência usam volumes. O provisionador prepara entidades e dispositivos de modo idempotente. A configuração de cena, política e regras reside em `config.yaml`; credenciais e portas em `.env` (gerado localmente).

Veja também [diagrama vetorial no artigo](../artigo/figuras/arquitetura.pdf) e [decisões](decisoes/).
