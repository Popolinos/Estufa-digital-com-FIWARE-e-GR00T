# Etapa 3 — Integração dos dois stacks

## Fluxo implementado

```mermaid
flowchart LR
  subgraph Simulation[Processo ManiSkill Python 3.10]
    P[ESP32 virtual / RK4 6 setores]
    S[Owner SAPIEN / Google Robot]
    Q[Gerenciador de missão]
    I[Worker PolicyClient]
    T[Publicador snapshots]
    Q --> S
    S --> I
    I --> S
    S --> T
  end
  G[GR00T externa] <--> I
  P <--> M[Mosquitto]
  Q <--> M
  T --> M
  M <--> R[Regras Python 3.12]
  M <--> A[IoT Agent]
  A <--> O[Orion]
  R <--> O
  M --> C[Projeção de contexto]
  C --> O
  M <--> CLI[CLI operador]
  O --> H[Cygnus / MySQL legado]
  M -. Etapa 4 .-> W[Gateway WebSocket / Godot]
```

## Compatibilidade

- Os 18 dispositivos e formatos JSON legados da Etapa 2 permanecem. `sample_seq` identifica uma rodada de sensores; a perda de uma medida invalida a janela física daquele lote, mas não impede a identificação de frescor e lacunas.
- O novo contrato MQTT permanece v1. `configure.params` ganha campos opcionais `mission_mode` e `hour`; `mission` ganha `mode` e `evidence_file` opcionais. Mensagens da Etapa 2 continuam válidas. Campos estendidos são necessários para distinguir manutenção manual/autônoma e referenciar a evidência de inspeção.
- O controlador físico, câmera, convenções da garra, braço e configuração GR00T são os do Stack 2. A única mudança no ambiente é reduzir renderizações não essenciais no modo integrado e instrumentar tempo físico.
- O modelo físico RK4 e catálogo originais foram copiados para `unified/`, com generalização para seis canteiros e parâmetros configuráveis. Os originais permanecem em `source/`.
- O modo de controle ambiental do Orion `DigitalTwin` é independente do modo da manutenção robótica. O CLI permite controle manual temporário; os campos persistentes originais são lidos pelo motor.
- `Robot`, `Mission` e `AnomalyAlert` são projetados no Orion. As entidades legadas, provisionamento e histórico não são substituídos. A pose de cada link e objeto dinâmico é enviada em `scene/state`, no frame ManiSkill, com quaternion wxyz; a transformação para Godot será feita na Etapa 4.

## Riscos e limites

- Não foram medidos FPS, RTF real, uso de GPU ou latência p95; as taxas YAML são metas/limites de publicação. O campo `physics_time_s` contabiliza passos explícitos de navegação e braço; na ação oficial usa `_sim_steps_per_control` quando presente, senão a frequência de controle (fallback documentado de 3 Hz). Exclui o assentamento inicial. Requer confirmação na versão instalada.
- Nenhum teste Docker ou GPU real foi possível. `GROOT_REF=main` e o fork do SimplerEnv continuam sujeitos a variação; reutilizar a imagem funcional e fixar o commit verificado é preferível. O PolicyClient rejeita modalidades e horizontes incompatíveis; conexão TCP não prova a inferência.
- O loop da física é único; não roda em paralelo à ação VLA pendente. O worker ambiental usa tempo monotônico real e aceleração própria. MQTT e Orion não controlam diretamente a thread física. As publicações QoS 0 são descartáveis, o ACK QoS 1 tem cache finito em memória. Não há spool persistente de comandos/eventos no simulador. Ainda é preciso validar recuperação de perda de rede no broker real.
- Um objeto por missão de manutenção. A retenção física assistida já existente não foi validada nesta GPU e cena. Uma missão de pick só retorna sucesso se agarramento e elevação forem confirmados; falha de alcance ou perda de objeto é reportada, sem teletransporte.
- O diagnóstico não promete detectar defeitos sem estímulo suficiente, nem confunde coleta de um cilindro com reparo físico. A análise de ruído e lacunas possui limiares heurísticos, sujeitos a falsos positivos; falta teste de calibração de todas as falhas/climas reais.
- O motor de regras é uma primeira porta funcional, não uma equivalência completa linha a linha do GDScript: previsão de 60 min e gráficos de erro do modelo original pendentes; estado interno das janelas não persiste entre reinícios do serviço. Histórico específico das novas entidades e manifesto visual completo também pendentes.
- A UI Godot e a ponte WebSocket não estão nesta etapa. O CLI é um instrumento de homologação; a inspeção produz arquivo JPG no volume de resultados e referência na missão, não uma conclusão de diagnóstico visual. A ACL não é substituto de isolamento de rede; portas do Compose são locais, a GR00T externa é administrada separadamente.

## ASSUMPTION:

- A manutenção automática continua desligada por padrão. O operador deve selecionar modo autônomo e habilitar as ações por regra. A fileira 1 continua sendo o ponto de inspeção de cada setor; falhas globais usam mesa 1/fileira 1, ajustável no YAML.
- Sensores são amostrados a cada 5 s reais, modelo a cada 0,25 s, aceleração 60x. O modelo ambiental mantém área e volume anteriores, dividindo a área entre seis setores independentes. Culturas/coeficientes repetem A–C em D–F conforme Etapa 2.
- Amplitude de ruído e limiar de lacunas novos são heurísticos de teste: ±8 °C, ±450 ADC, ±20.000 lux, perda ≥30% em janela de 12 intervalos (mínimo 4). São configuráveis. O efeito da válvula defeituosa (20%) foi mantido do código legado.
- Uma missão autônoma é tentada uma vez por alerta; não há repetição automática ilimitada, nem deposição obrigatória. A garra deve ser liberada conscientemente antes de uma nova coleta.
- A deduplicação guarda até 4.096 ACKs por execução. Timeout, lease, filas e janelas estão no YAML. O número de ações físicas entre snapshots é definido pela implementação original, e não por uma meta de FPS.

## Validação local

`bash tasks.sh test` (depois de setup) ou, no ambiente Python de desenvolvimento, `PROJECT_ROOT="$PWD" python -m pytest -q -p no:cacheprovider tests`. Resultado local: 29 aprovados. Faça a sequência de diagnóstico e falhas do README, confira a chegada de telemetrias no Orion, o ACK e o arquivo de evidência. Para homologação de desempenho, compare a V1.4 original e a integração no mesmo cenário, com GPU e servidor GR00T idênticos, medindo tempo de inferência, tempo de ação, frequência de novas poses e utilização/VRAM. Godot FPS só será medido após a Etapa 4.
