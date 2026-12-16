# Roteiro de homologação e demonstração

Objetivo: homologar primeiro a comunicação, depois a física, a VLA e a interface. Execute tudo no Ubuntu do operador, com GPU NVIDIA de 16 GB. Não há aprovação de runtime registrada nesta entrega. Todos os testes são de simulação, não de hardware real.

## 1. Registrar o ambiente e verificar infraestrutura

Com a GR00T externa executando, pare outros stacks. Em uma instalação nova, `bash tasks.sh setup`, configure o host em `config.yaml`, depois:

```bash
bash tasks.sh doctor
bash tasks.sh check-groot
bash tasks.sh test
bash tasks.sh ui-check
bash tasks.sh infra
bash tasks.sh check-iot
```

Aceite: CUDA inicializado e vendor Vulkan `0x10de`; servidor GR00T alcançável (TCP apenas); testes Python verdes; smoke Godot sem erros de parse ou importação; publicação sintética chega ao Orion e ACL bloqueia comandos pela credencial de sensor. Não execute `check-iot` simultaneamente com o simulador. Se falhar, consulte logs antes de avançar.

Registre as versões efetivas com `nvidia-smi`, `docker version`, `docker compose version`, `nvidia-ctk --version`, executável Godot `--version` e, no checkout externo GR00T, `git rev-parse HEAD` e `git submodule status --recursive`. Depois de iniciar `simulation`, use `docker compose --profile integrated exec simulation cat /opt/groot-revision.txt` (se a imagem base o contém) e `docker compose --profile integrated exec simulation python --version`. Anote versões dos pacotes pelo ambiente Python do container; não utilize o Python do host para rodar o sistema. Não publique `.env` nem credenciais.

## 2. Validar o mundo de referência

```bash
bash tasks.sh up reference
bash tasks.sh ps
bash tasks.sh check-stack
bash tasks.sh godot
```

Aceite: manifesto do run atual, robô visível, câmera original acessível, MQTT e Orion ativos. Na aba Operação envie `Pick up the coke can` pelo comando **Executar VLA**. Não use o botão de manutenção com mapa no mundo de referência. Registre sucesso ou falha física, latência e erros de modalidades. Se a política não funcionar nesse mundo, investigue a GR00T/controlador antes da estufa. Se necessário use `baseline reference` para isolar a integração, depois `up reference` para retornar ao sistema unificado.

## 3. Validar estufa principal e amigável

Feche Godot e use `bash tasks.sh up greenhouse-friendly`, seguido de `bash tasks.sh godot`. Repita depois com `greenhouse`.

| Cenário | Procedimento | Aceite |
|---|---|---|
| Cena física | Câmera livre e seleção de alvos | 6 mesas, 24 posições, robô e objetos representados sem divergência crítica |
| Navegação | Mesa 1/fileira 2, depois mesa 4/fileira 3 | Sem movimento lateral; pose de trabalho alinhada, sem colisão impeditiva |
| Braço | Botão pose inicial | Somente juntas do braço mudam; câmera e dedos preservados |
| Garra | Abrir e fechar em espaço livre | Sem inversão, sem alteração indevida da câmera |
| Pick Up manual | Selecionar alvo e executar manutenção | Grasp/lift confirmados, pose transporte, objeto retido e ACK final |
| Pick Up subsequente | Tentar nova coleta com objeto na garra | Rejeição/falha explícita, sem abrir garra involuntariamente |
| Transporte | Com objeto já agarrado, solicitar navegação | Sem perder objeto ou movimentar lateralmente |
| Inspeção | Selecionar alerta e executar inspeção | Navegação e evidência JPG exibida; sem falsa confirmação de reparo |
| Câmera independente | Orbitar Godot durante pose fixa | Câmera da VLA não muda |

As poses de trabalho, retenção assistida e fidelidade visual devem ser verificadas fisicamente no SAPIEN. Não considere o teste numérico como garantia.

## 4. Testes ambientais e alertas

Use a UI ou o CLI, mas **não comande pelo CLI e pela UI simultaneamente**. Para CLI, feche Godot. Os comandos abaixo usam `tasks.sh`; monitore alertas em outro terminal com `bash tasks.sh cmd alerts` (somente leitura). Na UI, use aba Ambiente e remova a falha ao final. Modo manual inicialmente.

| Caso | Injeção CLI | Critério esperado |
|---|---|---|
| Válvula F com efeito reduzido | `bash tasks.sh fault valv006 stuck_actuator on` + `bash tasks.sh cmd actuate '{"device_id":"valv006","action":"on"}'` | `effect:valv006`, setor F, após duas janelas válidas de 20 min simulados e separação suficiente das hipóteses |
| Sensor congelado | `bash tasks.sh fault solo004 frozen_sensor on` | `frozen:solo004`, após 10 comparações repetidas, conforme YAML |
| Ruído | `bash tasks.sh fault dht001 noisy_sensor on` | `noise:dht001`, após 3 confirmações acima do limiar (depende do ruído sorteado) |
| Perda de pacote | `bash tasks.sh fault solo002 packet_loss on 1` | `packet_loss:solo002` após janela de ausência de amostra (default 20 s) |

Remova cada falha com o mesmo comando substituindo `on` por `off` (sem probabilidade). Observe a resolução do alerta após recuperação e janela válida. Desabilite temporariamente uma regra conflitante se ela estiver desligando o atuador; não force um alerta sem estímulo suficiente. Confirme chegada ao Orion e destaque do setor no Godot. Verifique a independência de solo/irrigação nos seis setores. Não trate limiares heurísticos como detecção garantida para qualquer clima.

### Autonomia e robustez

1. Configure `automatic_by_rule` para `packet_loss: inspect`, habilite `auto_inspection` e aplique Autônomo na UI. Injete perda total em `solo002`; o robô deve inspecionar o alvo B e retornar evidência, uma tentativa por alerta. Remova falha e volte a Manual.
2. Para manutenção autônoma, habilite `auto_pick` e autorize a regra de efeito físico. Confirme uma única coleta após alerta elegível; se a garra estiver ocupada não deve iniciar nova coleta bem-sucedida. Não use automação antes de homologar o Pick Up manual.
3. Durante uma missão manual, teste pausa/retomada e abortar enquanto a VLA aguarda. Resposta tardia não deve movimentar o robô depois do aborto. Feche a interface durante missão manual e verifique interrupção após lease (5 s default) na próxima fronteira segura. Autonomia não depende de lease do operador; desabilite-a antes de testar desconexão manual.
4. Teste broker indisponível em uma execução de teste, sem outros projetos dependentes: `docker compose stop mosquitto`; confirme cancelamento/indisponibilidade, depois `docker compose up -d mosquitto`. Verifique recuperação, sem executar comando antigo. Se necessário recoloque a integração com `bash tasks.sh up greenhouse-friendly` (reset físico).
5. Reabra o Godot e verifique que estado anterior não termina indevidamente um novo comando. Confirme histórico após chegada de amostras ao Cygnus/MySQL. Registre discrepâncias.

## 5. Benchmark comparável

Não há valores de FPS medidos nesta entrega. Faça no mesmo PC, com o mesmo servidor GR00T, seed, checkpoint e ação, sem outros mundos físicos abertos. Use o modo manual e o mesmo alvo (mesa 1/fileira 2) nas estufas. Compare pelo menos três repetições por condição, com cena inicial limpa (recriar simulação entre repetições) e registre sucesso da coleta. Exclua o tempo de build e carregamento inicial.

Condições: principal/conservador, amigável/conservador, principal/balanceado e Godot fechado (CLI), depois chunk 4 somente se chunk 2 homologado. Para comparação com V1.4, use a UI baseline isolada, mesma tarefa e equipamento. Não compare FPS JPEG com FPS Godot como se fossem a mesma métrica; compare duração da missão, RTF, VRAM e sucesso.

Terminal 1: inicie o mundo, aguarde pronto. Terminal 2:

```bash
set -o pipefail
bash tasks.sh bench 120 | tee results/bench_main_conservative.json
```

Durante a janela, envie uma missão pela UI. Em outro terminal, registre GPU (Ctrl+C para terminar):

```bash
nvidia-smi --query-gpu=timestamp,memory.used,memory.total,utilization.gpu --format=csv -l 1 > results/gpu_main_conservative.csv
```

Opcional: `docker stats` em outro terminal para CPU/RAM. Na UI registre FPS, estados/s, RTF, ACK e latências; para Godot fechado, use `bash tasks.sh cmd pick '{"target":{"table":1,"row":2},"instruction":"Pick up the orange cylinder"}'` enquanto `bench` está ativo. O monitor é passivo (não renova lease, não envia comandos). O benchmark mede mensagens recebidas, não garante que cada uma represente um novo passo físico; `scene_distinct_physics_times` ajuda a distinguir. Os percentis da política são **amostrais** (publicação limitada); registre latências no servidor para um p95 completo se disponível. RTF pode ser 0 quando parado ou esperando inferência. `null` significa sem amostras.

| Métrica | Meta/critério inicial |
|---|---|
| FPS Godot | ≥30 no conservador; 60 alvo nos demais |
| Telemetria robô / cena | Alvos 10 / 20 Hz, respectivamente |
| Amostra ambiental | 0,2 Hz por dispositivo |
| Payload robô/cena | <2.048 / <8.192 bytes (comparar máximo e p95 observados) |
| Inferência p95 | <1.000 ms, meta a medir, não garantida |
| ACK p95 / início livre | <100 / <250 ms (registro UI/ACK e timestamps; benchmark não calcula estes percentis) |
| VRAM | Preferir margem livre ≥2 GiB; sem OOM |
| Física | Preservar taxa original de controle/integração, RTF documentado |
| Precisão | Não aceitar degradação evidente da taxa de sucesso em troca de FPS |

As metas estão em `config.yaml`. Para validar desacoplamento, compare duração, latências e RTF com Godot aberto/fechado, e com navegação da câmera livre. GPU compartilhada pode influenciar inferência, mesmo sem bloqueio de software. Não alegue isolamento de recursos absoluto.

### Ficha de resultados (preencher após execução)

| Mundo/perfil | Chunk | Tentativas/sucessos | FPS | RTF | VRAM pico | Inferência p95 observada | Tempo missão | ACK |
|---|---:|---|---|---|---|---|---|---|
| Principal/conservador | 2 | — | — | — | — | — | — | — |
| Amigável/conservador | 2 | — | — | — | — | — | — | — |
| Principal/balanceado | 2 | — | — | — | — | — | — | — |
| Principal/sem UI | 2 | — | — | — | — | — | — | — |
| Baseline V1.4 | 2 | — | — | — | — | — | — | — |

## 6. Roteiro curto para apresentação acadêmica

1. Mostrar a estufa 3D e os seis setores, telemetrias do MQTT/Orion e histórico.
2. Injetar perda de pacote ou sensor congelado; mostrar alerta e zona destacada.
3. Executar inspeção ativa e mostrar evidência RGB original.
4. Em modo manual, escolher uma fileira e executar uma manutenção Pick Up até a pose de transporte.
5. Se previamente homologado, mostrar autorização por regra e inspeção autônoma.
6. Apresentar métricas realmente medidas, limitações e arquitetura com separação de frequências.

Não use valores estimados como resultados experimentais. Se a tarefa de manipulação falhar, apresente o ACK e o diagnóstico, não um sucesso fabricado.
