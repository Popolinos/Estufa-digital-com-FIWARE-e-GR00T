# Estufa Digital — Etapa 3/5

Integração MQTT, FIWARE, ESP32 virtual, física ambiental de seis setores, regras de consistência e missões Google Robot/ManiSkill. GR00T continua externa. O Godot será implementado na Etapa 4; nesta etapa a operação é pelo terminal. **O ZIP é autocontido quanto ao código; dependências e modelos são obtidos durante o build.**

## 1. Instalação do zero (Ubuntu 24.04)

Pré-requisitos: Docker Engine + Compose v2, driver NVIDIA funcional, NVIDIA Container Toolkit configurado, servidor GR00T compatível já em execução. Não é necessário instalar Python no host.

Extraia o ZIP, abra o terminal na pasta `Estufa_Digital_Etapa3` e execute:

```bash
bash tasks.sh setup
nano config.yaml
bash tasks.sh up
```

Em `config.yaml`, confirme `groot.server.host` e `port` (padrão `host.docker.internal:5555`). Se o servidor estiver no host Linux, ele precisa aceitar conexões vindas da rede Docker; a interface de loopback do host não é a interface da bridge. Use o mesmo endereço funcional da V1.4. Não exponha a GR00T à internet. `setup` gera `.env` com credenciais aleatórias; não compartilhe esse arquivo.

A estufa principal é o mundo padrão. Para selecionar outro mundo: `bash tasks.sh up greenhouse-friendly` ou `bash tasks.sh up reference`. O comando `up` sobe a infraestrutura, provisiona os 18 dispositivos e inicia os serviços integrados. Aguarde o estado saudável em `bash tasks.sh ps` e a mensagem `Integrated world ready` nos logs. Apenas uma instância física integrada por vez.

**Se já existir a imagem V1.4**, após `setup`, rode `bash tasks.sh reuse-sim estufa-maniskill:v1.4` antes de `up`. Isso reaproveita o ambiente já instalado, acrescentando somente as dependências e módulos da integração. Alternativamente, `bash tasks.sh build-sim` constrói a base a partir do fork referenciado no Stack 2. `GROOT_REF` continua `main` por falta do commit do servidor existente; fixe a revisão conhecida em `.env` antes de um build novo.

Se a Etapa 2 estiver em execução, pare-a primeiro na pasta antiga com `bash tasks.sh stop`. Para instalação isolada, a Etapa 3 usa `COMPOSE_PROJECT_NAME=estufa-digital-stage3` e volumes novos. Para reutilizar os dados da Etapa 2, copie o `.env` dela **antes de executar setup** (preserve senhas e nome de projeto; não execute ambas as versões em paralelo). Não use volumes antigos com senhas novas.

## 2. Diagnóstico

```bash
bash tasks.sh doctor
bash tasks.sh check-groot
bash tasks.sh ps
bash tasks.sh logs simulation
```

`doctor`: driver, toolkit, CUDA e Vulkan. `check-groot`: verifica TCP; a compatibilidade do modelo e horizonte é conferida quando uma tarefa chama o PolicyClient. Se quiser testar somente MQTT→Orion e ACL, rode `bash tasks.sh infra` e `bash tasks.sh check-iot` **antes de iniciar o simulador integrado** (esse teste publica amostra artificial que pode competir com a amostra real).

`bash tasks.sh test` executa os testes automatizados no container Python 3.12. O simulador usa o Python 3.10 do Stack 2.

## 3. Operação — modo manual

Em um terminal, monitore:

```bash
bash tasks.sh cmd watch
```

Em outro terminal, execute uma missão por vez:

```bash
bash tasks.sh cmd goto '{"target":{"table":1,"row":2}}'
bash tasks.sh cmd arm_initial
bash tasks.sh cmd pick '{"target":{"table":1,"row":2},"instruction":"Pick up the orange cylinder"}'
```

`pick`: navegação diferencial → pose inicial somente do braço → GR00T → confirmação de agarramento/elevação → pose de transporte → encerramento. Não existe entrega obrigatória em outra mesa. O comando é rejeitado se já houver uma peça na garra. Libere-a conscientemente em local apropriado antes de outra coleta.

Outros comandos:

```bash
bash tasks.sh cmd home
bash tasks.sh cmd arm_transport
bash tasks.sh cmd gripper '{"close":false}'
bash tasks.sh cmd gripper '{"close":true}'
bash tasks.sh cmd vla '{"instruction":"Pick up the orange cylinder","success_mode":"pick"}'
```

Para pausar, retomar ou abortar, use o `mission_id` mostrado no ACK de uma missão em andamento, em outro terminal (mantenha o terminal que iniciou a missão aberto para renovar a lease):

```bash
bash tasks.sh cmd pause '{"mission_id":"<UUID>"}'
bash tasks.sh cmd resume '{"mission_id":"<UUID>"}'
bash tasks.sh cmd abort '{"mission_id":"<UUID>"}'
```

Fechar o terminal de comando deixa a lease expirar; o robô interrompe a missão na próxima fronteira segura. A resposta atrasada da VLA é descartada. A física não avança durante a espera de inferência ou pausa, para não invalidar a observação. Uma chamada já em andamento não é cancelada remotamente; o novo comando VLA aguarda a liberação do cliente (é rejeitado enquanto a limpeza estiver pendente). As missões terminam com `succeeded`, `failed`, `aborted` ou `timed_out`. Ações VLA sem critério verificável terminam como `unverified` quando chegam ao limite, não como sucesso.

## 4. Falhas e regras ambientais

Abra o monitor de alertas: `bash tasks.sh cmd alerts`. Comandos de teste independentes (remova a falha anterior antes de iniciar outra):

| Cenário | Comando | Evidência esperada |
|---|---|---|
| Válvula reporta ON, mas irrigação insuficiente | `bash tasks.sh fault valv006 stuck_actuator on` e `bash tasks.sh cmd actuate '{"device_id":"valv006","action":"on"}'` | `effect:valv006`, setor F, após duas janelas válidas de 20 min simulados |
| Sensor congelado | `bash tasks.sh fault solo004 frozen_sensor on` | `frozen:solo004`, após repetições suficientes (10 comparações iguais) |
| Ruído anômalo | `bash tasks.sh fault dht001 noisy_sensor on` | `noise:dht001`, após 3 diferenças consecutivas acima do limiar |
| Perda total de mensagens | `bash tasks.sh fault solo002 packet_loss on 1` | `packet_loss:solo002`, após 20 s reais sem amostra |
| Perda intermitente | `bash tasks.sh fault solo002 packet_loss on 0.5` | alerta quando a fração de lacunas supera o limite da janela ou a medida fica antiga |
| Remover uma falha | `bash tasks.sh fault solo002 packet_loss off` | recuperação quando novas medidas forem suficientes; para atuador, precisa teste físico válido |

O `stuck_actuator` reproduz a falha original `defeito`: ventilador/tela sem efeito e válvula com 20% de efeito (entupimento). Para diagnosticar, o atuador precisa estar ligado e produzir diferença física mensurável; à noite a tela pode não ser observável. Não se utiliza a flag de injeção como entrada do diagnóstico. A perda de pacote afeta as amostras legadas e enriquecidas. As falhas possuem duração opcional em segundos reais: `bash tasks.sh fault solo002 packet_loss on 1 60`.

O motor de consistência usa parâmetros de projeto diferentes dos da planta, compara hipóteses H0/H1, rejeita resíduos isolados, verifica iluminação/sombreamento, congelamento, ruído e frescor. A ausência de observabilidade não é tratada como prova de falha. O relógio ambiental é separado da física robótica e pode avançar 60 vezes mais rápido. A alteração de hora reinicia as janelas de diagnóstico.

```bash
bash tasks.sh cmd configure '{"time_scale":60,"climate":"sol"}'
bash tasks.sh cmd configure '{"hour":9}'
```

O motor de controle lê entidades `ControlRule` do Orion: histerese, horários (inclusive virada da meia-noite), tempo mínimo, duração máxima, travamento/rearme e prioridade. Regras de exemplo estão desabilitadas originalmente. Controle manual direto pelo MQTT tem prioridade temporária de 60 s; o controle persistente usa `DigitalTwin.automaticControl` e `DigitalTwin.manualActuators` no Orion, como no Stack 1. A edição visual volta na Etapa 4. Não execute o Godot antigo com regras ativas simultaneamente, pois duplicaria o motor de automação.

## 5. Inspeção ativa e manutenção autônoma

No monitor de alertas, copie `alert_id` e `target.table/row`. Para solicitar inspeção:

```bash
bash tasks.sh inspect <UUID_DO_ALERTA> 6 1
```

A missão vai ao ponto de atendimento e salva `results/inspection_<mission_id>.jpg`, sem pretender diagnosticar visualmente o defeito. A imagem é referenciada em `mission.state.evidence_file`; a visualização no Godot será feita na Etapa 4. Para reconhecer o alerta:

```bash
bash tasks.sh cmd ack_alert '{"alert_id":"<UUID_DO_ALERTA>"}'
```

Para ligar a manutenção automática, em `config.yaml`, configure:

```yaml
missions:
  mode: autonomous
  auto_inspection: true
  auto_pick: true
rules:
  automatic_by_rule:
    effect: pick
    packet_loss: inspect
    frozen: inspect
    noise: inspect
```

Edite apenas os campos acima, sem substituir as outras chaves do YAML. Pode especificar uma regra exata, por exemplo `'effect:valv006': pick`. Execute `bash tasks.sh up` para recriar/recarregar se necessário, ou `bash tasks.sh restart simulation rules` para recarregar a configuração. O modo do robô também pode ser alterado sem reiniciar:

```bash
bash tasks.sh cmd configure '{"mission_mode":"autonomous"}'
```

O modo manual impede a admissão de missões automáticas. As chaves `auto_inspection`/`auto_pick` e o mapeamento por regra são configurados no YAML; ficam desabilitados por padrão. Apenas uma tentativa automática por alerta aberto, sem repetir indefinidamente. Uma coleta concluída não corrige por si só a física da estufa: o alerta fica aberto até novas evidências coerentes ou mudança de execução. A garra ocupada impede uma segunda coleta. O operador pode pausar/abortar inclusive uma missão autônoma.

## 6. Acesso e arquitetura de execução

| Serviço | Endereço no host |
|---|---|
| MQTT | `127.0.0.1:1883` |
| Orion NGSI v2 | `http://127.0.0.1:1026` |
| IoT Agent | `http://127.0.0.1:4041` |
| API de histórico | `http://127.0.0.1:8090` |
| GR00T | Externa, configurada no YAML |

A simulação integrada não publica porta HTTP. `bash tasks.sh baseline greenhouse` inicia a interface original de teste (porta 9999), mas para a simulação e regras integradas; o perfil de referência usa 9998 e o friendly usa 9997. Para retornar à integração: `bash tasks.sh up`.

- `unified/main.py`: único proprietário da cena SAPIEN, inicia ambiente e serviços auxiliares.
- `unified/plant.py`, `fisica.py`, `dispositivos.py`: modelo RK4, seis setores, 18 dispositivos, telemetria legada + enriquecida e falhas.
- `unified/missions.py`: comando validado, máquina de estados, lease, deduplicação, execução VLA assíncrona, retenção da garra e snapshots.
- `unified/rules.py`: diagnóstico físico e controle de automação independente, alertas e inspeção/pick automáticos.
- `unified/context.py`: projeção de baixa frequência de robô e missão para Orion.
- `unified/cli.py`: cliente MQTT de homologação temporário (o gateway WebSocket e Godot chegam na Etapa 4).

O loop de física usa o controlador e a frequência originais. A visão geral contínua SAPIEN/JPEG é desativada no caminho integrado; a câmera VLA original continua sendo produzida a cada ação oficial, sem modificação de pose, resolução ou normalização. Durante movimentos manuais, evita-se capturar imagens intermediárias; a observação é renovada ao fim. Snapshot de transformações é separado da publicação. Telemetria QoS 0 pode perder atualizações; não bloqueia a cena. Metas de envio: robô 10 Hz, transformações 20 Hz, sensores 0,2 Hz, política 2 Hz. Frequência de envio não é FPS real nem frequência de novas poses. O caminho VLA ainda aguarda a resposta de cada chunk por segurança; nenhuma ação baseada em uma observação futura estimada é aplicada. Não há benchmark de FPS/VRAM real nesta etapa.

## 7. Parar, retomar e excluir

| Operação | Comando |
|---|---|
| Parar | `bash tasks.sh stop` |
| Retomar | `bash tasks.sh resume` |
| Reiniciar serviço | `bash tasks.sh restart simulation` |
| Estado | `bash tasks.sh ps` |
| Logs | `bash tasks.sh logs rules` |
| Remover containers, manter volumes | `bash tasks.sh down` |
| Remover containers e dados do projeto | `bash tasks.sh delete --yes` |

A retomada reinicia a simulação; não retoma automaticamente uma missão interrompida. Para excluir também as imagens específicas da Etapa 3, após `delete`, rode `docker image rm estufa-digital/sim:stage3 estufa-digital/services:stage3` (se existirem e não forem usadas por outro container). Não remove GR00T externa, modelos do host, imagem base compartilhada nem arquivos locais de `results/`; exclua a pasta se quiser removê-los. Nenhuma limpeza global do Docker é realizada.

## 8. Validação e limites da entrega

Resultados locais: **29 testes pytest aprovados**, incluindo os 13 da Etapa 2, matemática e contratos da planta, consistência de válvula, congelamento, ruído, perda de pacote, histerese, limites de duração, admissão e deduplicação, lease, ponte de política com mock e descarte de resposta atrasada. Os testes não usaram GPU, Docker, broker real, Orion real ou GR00T real. O ambiente de desenvolvimento não tem Docker nem Paho instalados; as dependências estão nos Dockerfiles. O build, a conectividade, a renderização, os agarramentos e as métricas reais precisam de homologação no Ubuntu.

A interface web antiga é apenas baseline. A nova visualização Godot, manifesto visual completo/meshes do robô, interpolação, gateway WebSocket, editor de regras, gráficos e polimento ficam para a Etapa 4. Nesta etapa a cena dinâmica é publicada com IDs de links/objetos e quaternions wxyz no frame ManiSkill. A previsão comparativa de 60 min e gráficos do gêmeo original não foram portados ainda; o diagnóstico H0/H1 e controle foram portados. Entidades de missão/alerta persistem no Orion; a assinatura Cygnus legada continua intacta, o histórico específico das novas entidades não foi migrado para Cygnus nesta entrega. QoS 1 e cache de deduplicação não constituem entrega persistente exatamente uma vez: as filas são limitadas, a deduplicação é por execução, e reiniciar invalida comandos antigos. Requer teste real de reconexão, ACL, robustez e desempenho. Ver `docs/ETAPA3.md` para decisões e premissas.
