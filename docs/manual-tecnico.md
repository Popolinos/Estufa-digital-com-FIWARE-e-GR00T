# Estufa Digital — Final 1.5.2

**Atualização Final 1.5.2:** [Três culturas, recipientes elevados e painel recolhível](docs/CORRECAO_FINAL_1_5_2.md).

**Atualização Final 1.5.1:** [Escala configurável das frutas](docs/ESCALA_FRUTAS.md).

**Novo cenário:** [Estufa de frutas — atualização, operação e calibração](docs/CORRECAO_FINAL_1_5.md).

**Atualização Final 1.4:** [Calibração de aproximação e câmera](docs/CORRECAO_FINAL_1_4.md).

**Atualização Final 1.3:** [Aproximação, automação e câmera experimental](docs/CORRECAO_FINAL_1_3.md).

**Atualização Final 1.2:** correções da exportação 3D, diagnóstico ambiental, acesso às regras Orion e execução Pick Up. [Atualização e homologação](docs/CORRECAO_FINAL_1_2.md). A [correção Godot anterior](docs/CORRECAO_GODOT.md) permanece incorporada.

ManiSkill + Google Robot + GR00T externa + MQTT + FIWARE + Godot. Seis setores independentes, 18 dispositivos virtuais, manutenção de um único Pick Up por missão, operação manual/autônoma e inspeção ativa.

## Quickstart — 3 passos

Pré-requisitos: Ubuntu 24.04, Docker Engine com Compose v2, driver NVIDIA e NVIDIA Container Toolkit configurados, Godot 4 desktop (projeto original declara 4.7) e servidor GR00T compatível já em execução. Python no host não é necessário. Extraia o ZIP, abra o terminal na pasta `Estufa_Digital` e pare os stacks antigos na pasta deles para liberar as portas.

1. **Preparar:** `bash tasks.sh setup`. Em `config.yaml`, confirme `groot.server.host` e `port` (use o endereço que funcionou anteriormente). Se necessário, defina `GODOT_BIN` em `.env`.
2. **Iniciar backend:** `bash tasks.sh up`.
3. **Abrir Godot:** `bash tasks.sh godot`.

Aguarde a interface indicar conexão e carregar a cena. A primeira inicialização baixa dependências e assets; não há necessidade de reinstalar a GR00T. Use `bash tasks.sh ps` e `bash tasks.sh logs simulation` para acompanhar o carregamento. O pacote contém as etapas 1–5; **não é necessário instalar nenhuma etapa anterior**. Esta é a versão candidata à homologação, não um sistema já homologado na GPU alvo.

## Setup único

### 1. GPU e GR00T

A GR00T roda separadamente, conforme decisão do projeto. Configuração padrão:

```yaml
groot:
  server:
    host: host.docker.internal
    port: 5555
    timeout_ms: 30000
    token_env: GROOT_API_TOKEN
  checkpoint: nvidia/GR00T-N1.7-SimplerEnv-Fractal
  embodiment_tag: SIMPLER_ENV_GOOGLE
  inference:
    n_action_steps: 2
    max_actions: 240
    confirmation_steps: 6
```

Edite os campos existentes; não substitua todo o YAML por esse trecho. No Linux, `host.docker.internal` aponta para o host via bridge; um servidor que escuta **somente** em `127.0.0.1` não será alcançável pelo container. Preserve a configuração de escuta já funcional, restrinja o acesso à rede local necessária e use token se suportado. Não exponha a GR00T à internet. As portas publicadas pelo nosso Compose são todas de loopback; a GR00T externa é administrada separadamente.

```bash
bash tasks.sh doctor
bash tasks.sh check-groot
```

O primeiro verifica driver, toolkit, CUDA e dispositivo Vulkan NVIDIA; o segundo somente a conexão TCP. Uma inferência real é necessária para validar modalidades, horizonte e checkpoint. A correção de `libxext6` está incluída no doctor.

### 2. Reaproveitar imagem já construída (opcional)

Depois de `setup`, caso exista a imagem verificada V1.4:

```bash
bash tasks.sh reuse-sim estufa-maniskill:v1.4
```

Se `estufa-digital/maniskill:stage2` já existe, `up` a reutiliza. O build da camada integrada usa essa base. Para preservar dados de uma instalação anterior, copie seu `.env` para a nova pasta **antes** do `setup`, após encerrar a versão antiga com `down`; preserve o nome de projeto e as senhas. Reaplique apenas os ajustes locais do YAML. Uma instalação nova usa volumes novos (`estufa-digital-final`). Não misture volumes antigos e credenciais recém-geradas.

### 3. Configuração

| Arquivo | Finalidade |
|---|---|
| `config.yaml` | Modelo ambiental, seis setores, navegação, GR00T, missões, regras, falhas, perfis visuais e metas |
| `.env` (gerado por setup) | Portas externas, credenciais, imagem base, caminho Godot e token opcional da GR00T |
| `maps/` | Poses de navegação e alvos físicos |
| `contracts/` | Tópicos e schemas MQTT; não alterar unilateralmente o namespace ou os contratos |

Exemplo: mude um limiar em `rules` e execute `bash tasks.sh reload rules` (sem rebuild). Para mudanças do modelo físico ou da GR00T, pare a missão e use `reload simulation`; isso **reinicia o mundo físico**. Para alterar qualidade do Godot, edite `visualization.profile`, use `reload gateway`, reabra o Godot. Alterar taxas de publicação também exige `reload simulation`. Configurações de automação salvas no Orion têm precedência sobre defaults YAML. Os arquivos não são recarregados automaticamente em tempo real.

## Uso diário

| Comando (`bash tasks.sh ...`) | Função |
|---|---|
| `up greenhouse` | Estufa principal (default) |
| `up greenhouse-friendly` | Estufa amigável para GR00T |
| `up greenhouse-fruit` | Estufa de maçãs, bananas e berinjelas com estação de classificação |
| `fruit-config` | Adicionar o novo mundo ao YAML existente, sem substituir ajustes |
| `up reference` | Ambiente oficial de referência, sem mesas |
| `godot` | Abrir interface desktop |
| `ps` | Estado de todos os serviços |
| `logs simulation` / `logs gateway` | Acompanhar logs; Ctrl+C encerra somente a leitura |
| `stop` | Parar serviços; feche o Godot também |
| `resume` | Subir serviços do último mundo selecionado |
| `restart SERVICE` | Reiniciar container existente |
| `reload SERVICE` | Recriar serviço integrado com config atual, sem rebuild |
| `down` | Remover containers/rede; preservar volumes |
| `delete --yes` | Remover containers e volumes deste projeto (irreversível) |

Para trocar mundo, use `up WORLD` (somente um mundo físico de cada vez). Parar ou recriar a simulação não salva poses, objetos ou missões em andamento; o banco contextual/histórico permanece nos volumes enquanto não executar `delete`. A referência não suporta navegação por mesa nem a missão `pick`; envie a instrução correspondente pelo botão VLA.

### Operação no Godot

**Operação:** selecione mesa e fileira pelo painel ou marcador 3D. Use `Ir ao alvo` ou `Manutenção · Pick Up`. A missão de coleta navega, retorna o braço à pose inicial (sem alterar câmera/dedos), executa GR00T, confirma agarramento/elevação e assume pose de transporte. Não há entrega obrigatória em outro local. Uma nova coleta exige liberar o objeto anterior. Use a garra manual em local apropriado.

**Câmera livre:** arraste com botão esquerdo para orbitar, direito para deslocar e scroll para zoom. `Seguir robô`, `Focar alvo` e `Visão geral` alteram apenas o Godot. O preview RGB é o último frame observado pela GR00T/SAPIEN, não uma segunda câmera controlável.

**Ambiente e alertas:** monitore seis setores, ligue/desligue atuadores, injete falhas e inspecione o local. Inspeção ativa registra evidência visual, sem prometer diagnóstico autônomo da imagem. Um Pick Up não sana automaticamente uma anomalia ambiental.

**Regras e histórico:** edite regras validadas em JSON e consulte as séries do Cygnus/MySQL. O modo padrão de manutenção é manual. Para automatizar, configure as autorizações por regra e aplique o modo Autônomo na aba Operação. Voltar a Manual impede novas missões automáticas; aborte a tarefa atual se necessário. As regras ambientais continuam executando sem o Godot. Não execute o Godot antigo em paralelo.

## Diagnóstico e testes

| Comando | Verificação |
|---|---|
| `bash tasks.sh doctor` | GPU, CUDA, Vulkan e sintaxe Compose |
| `bash tasks.sh check-groot` | Alcance TCP do servidor externo |
| `bash tasks.sh test` | Testes Python em container |
| `bash tasks.sh ui-check` | Smoke test Godot headless e GLB sintético |
| `bash tasks.sh check-stack` | Checagem passiva do run atual, telemetria, Orion e manifesto GLB |
| `bash tasks.sh bench 60` | Medição passiva por 60 s: taxas, payloads, RTF e latências observadas |
| `bash tasks.sh infra` | Subir somente infraestrutura em instalação parada |
| `bash tasks.sh check-iot` | Amostra artificial MQTT → Orion + teste de ACL; execute sem simulador integrado |
| `bash tasks.sh baseline greenhouse` | UI antiga do ManiSkill para diagnóstico isolado (localhost:9999) |
| `bash tasks.sh smoke reference` | Smoke do simulador original; para a instância integrada, se houver |

`check-stack` retorna código não zero se algum requisito de disponibilidade falhar. Não prova inferência, chegada de cada amostra ao Orion, renderização real ou sucesso de manipulação. Para isso, siga [Homologação](docs/HOMOLOGACAO.md). `bench` não envia comandos e não ocupa a sessão do operador. Execute-o durante uma missão para medir amostras de inferência; `null` significa que não houve medidas. Os percentis representam a telemetria observada (limitada a 2 Hz), não todas as chamadas internas. Salve os resultados em `results/`:

```bash
set -o pipefail
bash tasks.sh check-stack | tee results/check-stack.json
bash tasks.sh bench 60 | tee results/benchmark.json
```

## Desempenho

| Perfil | Janela | FPS alvo | Sombras | MSAA | Preview automático |
|---|---|---:|---|---:|---:|
| `conservative` (default) | 720p | 30 | Não | 0 | Não |
| `balanced` | 1080p | 60 | Não | 2 | 2 Hz |
| `quality` | 1080p | 60 | Sim | 4 | 4 Hz |

Prioridade: GR00T → estabilidade física → MQTT/regras → fluidez do Godot → qualidade visual. A câmera da VLA permanece 320×256 e a física utiliza frequência original. Não reduza a resolução da VLA nem quantize o checkpoint sem validar sua compatibilidade. `n_action_steps: 4` é um teste possível depois de validar 2 ações por inferência; mais ações por chamada reduzem consultas, mas podem reduzir capacidade de correção visual. Não confunda FPS do Godot com taxa de publicação ou RTF (tempo físico/tempo real). Orçamento estimado: GR00T 8 GiB, ManiSkill 1,5 GiB, Godot 1 GiB, desktop 1 GiB e reserva 2,5 GiB = 14 GiB; não são medições. Veja o roteiro de benchmark.

## Problemas comuns

| Sintoma | Ação |
|---|---|
| Porta 1883 ocupada | `docker ps` / `sudo ss -ltnp 'sport = :1883'`; pare o stack antigo ou ajuste `MQTT_PORT` no `.env` (não a porta interna) |
| Docker não reconhece NVIDIA | `nvidia-smi` no host, `sudo nvidia-ctk runtime configure --runtime=docker`, reinício do Docker (interrompe outros containers), `doctor` |
| Vulkan falha | Confirme que `doctor` encontra vendor NVIDIA; verifique dependências gráficas/ICD; CUDA sozinho não prova Vulkan |
| GR00T TCP indisponível | Verifique host/porta YAML e endereço de escuta do servidor, sem reinstalar o modelo |
| Godot não encontrado | Informe caminho absoluto do executável em `GODOT_BIN` no `.env` |
| Cena indisponível | `logs simulation`, `logs gateway`, manifesto `results/scene_manifest.json`, `check-stack` |
| FPS baixos | Perfil conservador, preview desligado, compare `bench` com a janela aberta/fechada em missões equivalentes |
| Tarefa falha | Confira câmera original, objeto visível, alinhamento, logs e retorno da política; teste a referência primeiro |

## Como excluir

`bash tasks.sh down` remove somente containers e rede, preservando dados. Para apagar dados do projeto use `bash tasks.sh delete --yes`. Faça backup primeiro. O comando não remove necessariamente imagens etiquetadas, não exclui `results/`, o Godot ou a GR00T externa. Para excluir imagens específicas, liste `docker images estufa-digital/*` e use `docker image rm` apenas nas imagens desejadas. Depois exclua a pasta do projeto conscientemente. Não use limpeza global do Docker.

## Versões e origem

| Componente | Versão declarada / origem |
|---|---|
| Mosquitto | `2.0.18` — Stack 1 |
| Orion NGSI v2 | `4.1.0` — Stack 1 |
| IoT Agent JSON | `3.7.0-distroless` — Stack 1 |
| MongoDB / MySQL | `6.0` / `8.0` — Stack 1 |
| Cygnus NGSI | `3.11.0` — Stack 1 |
| Python IoT/serviços | `3.12-slim` — Stack 1 |
| Paho MQTT | `2.1.0` — Stack 1 |
| FastAPI / Uvicorn | `0.115.6` / `0.34.0` — Stack 1 |
| HTTPX / PyMySQL | `0.28.1` / `1.1.1` — Stack 1 |
| Base GPU | `nvidia/cuda:12.4.1-runtime-ubuntu22.04` — Stack 2 |
| Python robô | `3.10` — Stack 2 (ambiente SimplerEnv) |
| ManiSkill2 / SAPIEN | Fork referenciado pelo submódulo SimplerEnv do Isaac-GR00T — Stack 2; revisão exata depende do build |
| GR00T | `N1.7-SimplerEnv-Fractal`, `SIMPLER_ENV_GOOGLE` — Stack 2; servidor externo |
| Godot | `4.7`, GL Compatibility — versão declarada em `project.godot` do Stack 1 |
| Novas dependências | PyYAML 6.0.2, jsonschema 4.23.0, pytest 8.3.4, NumPy 1.26.4 (testes), websockets 14.1 |

`GROOT_REF=main` vem do anexo e **não é um commit fixo**. Reaproveite a imagem funcional ou fixe a revisão verificada antes de um novo build. `groot/revisions.lock` sinaliza a revisão ainda não verificada. Tags como `mongo:6.0` também não fixam digest. Consulte [Homologação](docs/HOMOLOGACAO.md) para registrar versões reais.

## Arquitetura

```mermaid
flowchart LR
  subgraph Sim[ManiSkill - simulação]
    E[Modelo ambiental RK4 + ESP32 virtual]
    R[Google Robot + navegação diferencial]
    P[Worker PolicyClient]
    R <--> P
  end
  P <--> V[GR00T externa]
  E <--> M[Mosquitto]
  R <--> M
  M <--> I[IoT Agent JSON]
  I <--> O[Orion + MongoDB]
  M <--> D[Regras e diagnóstico]
  D <--> O
  O --> H[Cygnus + MySQL]
  M <--> G[Gateway WebSocket]
  O <--> G
  H --> G
  R --> F[GLB e preview sob demanda]
  F --> G
  G <--> UI[Godot no host]
```

```mermaid
flowchart TD
  U[Estufa_Digital] --> C[Compose / config / tasks]
  U --> S[simulation/baseline]
  U --> B[unified: planta, missões, regras, telemetria]
  U --> I[infrastructure: FIWARE, MQTT, doctor]
  U --> G[gateway + godot]
  U --> K[contracts + maps]
  U --> T[tests + docs]
  U --> L[source: referência Stack 1]
```

ManiSkill é a referência geométrica; Godot recebe GLB uma vez por execução e transformações, sem simular uma física paralela. Coordenadas `(x,y,z) → (x,z,-y)`. MQTT transporta eventos; Orion consolida o contexto. Regras ambientais usam tempo simulado, leases/timeouts usam tempo monotônico. A GR00T controla manipulação, não navegação. [Documentação das etapas e compatibilidade](docs/ETAPA5.md).

**Validação:** 43 testes Python integrados e 18 testes do baseline passaram localmente. O ambiente de desenvolvimento não executa Docker, Godot, SAPIEN/Vulkan ou GR00T real. Homologação física, visual, end-to-end e benchmark continuam pendentes; não há FPS medido nesta entrega.

## Experimentos científicos — artigo, etapa 3

A atualização inclui uma campanha experimental separada (E01–E09).
Veja [docs/ARTIGO_CAMPANHA_REDUZIDA.md](docs/ARTIGO_CAMPANHA_REDUZIDA.md). Por padrão, campanha reduzida (E03, E05, E08; 26 episódios).
Planejar sem executar: `bash tasks.sh research campanha-reduzida`. O plano original está disponível com `--full`. Recuperar relatório parcial sem simular: `bash tasks.sh research-report NOME`.
Pilotar comunicação: `bash tasks.sh research pilot-mqtt --pilot --only E01 --execute --fail-fast`.

### Experimento adicional E10 — horizonte de ação do GR00T
Ensaio independente da campanha reduzida: 30 coletas da banana por
horizonte 1/3/8 (90 episódios). Consulte [docs/EXPERIMENTO_E10.md](docs/EXPERIMENTO_E10.md).
Planejar: `bash tasks.sh research banana-horizonte --only E10`.
