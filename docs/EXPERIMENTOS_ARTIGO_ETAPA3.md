# Estufa Digital — etapa 3 do artigo científico (protocolo original)

> Para a campanha atual de 26 episódios, consulte [ARTIGO_CAMPANHA_REDUZIDA.md](ARTIGO_CAMPANHA_REDUZIDA.md). Este guia descreve o plano original, agora opcional com --full.

Base: Final 1.5.2. O artigo aprovado na etapa 2 está em `docs/artigo/`, sem
resultados inventados. Esta atualização adiciona uma campanha experimental
opt-in. O modo normal (`tasks.sh up`, Godot, MQTT e FIWARE) conserva a
configuração original. A automação ainda requer homologação no PC com
Docker, NVIDIA/SAPIEN/ManiSkill e servidor GR00T.

## 1. Aplicação da atualização

Na pasta Estufa_Digital da versão 1.5.2:

    unzip -o ~/Downloads/Estufa_Digital_Patch_Artigo_Etapa3.zip -d .
    bash tasks.sh setup

Não substituir o .env ou config.yaml pela versão de distribuição.
O patch não altera esses arquivos nem apaga volumes.

Pré-requisitos: Linux com Python 3 (planejador só usa biblioteca padrão),
Docker Compose, imagem de referência da simulação já construída, drivers
e servidor GR00T disponível. Se a imagem base ainda não existir:

    bash tasks.sh build-sim

A porta do servidor/pesos e câmeras são os de config.yaml. Confira
o checkpoint real do servidor: o cliente não o autentica nem controla sua
seed. Preencha server_metadata em experiments/settings.json caso conhecido.

## 2. Testar primeiro, sem rodar a campanha definitiva

Feche Godot e pare a operação normal para liberar a GPU:

    bash tasks.sh stop

Visualizar o plano completo sem Docker, sem alterações:

    bash tasks.sh research campanha-principal --full

Executar primeiro o piloto de comunicação MQTT (não exige a GPU):

    bash tasks.sh research pilot-mqtt --pilot --only E01 --execute --fail-fast

Depois um piloto da integração IoT, sincronização e inspeção:

    bash tasks.sh research pilot-iot --pilot --only E02,E03,E04 --execute --fail-fast

Piloto da coleta e da comparação (6 tentativas por método, uma por fruta/posição):

    bash tasks.sh research pilot-vla --pilot --only E05,E06 --execute --fail-fast

Piloto da robustez (E07 usa a referência E05 da mesma campanha):

    bash tasks.sh research pilot-robustez --pilot --only E05,E07 --execute --fail-fast

Piloto das ações automáticas e perda de enlace/duplicata:

    bash tasks.sh research pilot-integracao --pilot --only E08,E09 --execute --fail-fast

**Não executar em paralelo.** Cada piloto tem uma identificação única,
não entra nos resultados definitivos e deve ser analisado antes de fixar
settings.json e config.yaml. A campanha usa um projeto Compose próprio,
portas locais alternativas (settings.json), banco, volumes MQTT e runtime
separados. O programa recusa iniciar a GPU enquanto o simulador normal
estiver rodando. O banco normal não recebe a experiência. Imagens Docker
dos serviços são reconstruídas com código instrumentado (fora da campanha
a instrumentação é desativada). Os contêineres de pesquisa são encerrados
no finally; volumes de pesquisa são preservados, não removidos
automaticamente. Não há execução automática de ações na estufa normal.

## 3. Campanha definitiva

Depois de confirmar os pilotos, congelar calibração, settings.json e config.yaml:

    bash tasks.sh research campanha-principal --full --execute --fail-fast

Ou escolher subconjuntos (E07 exige E05 na mesma campanha):

    bash tasks.sh research campanha-manipulacao --only E05,E06,E07 --execute --fail-fast

O plano completo contém E01 (3 perfis × 500 mensagens e 30 conexões por perfil),
10 janelas E02, 60 episódios E03, 30 E04, 90 E05, 90 E06, 60 E07,
36 E08 (30 positivos + 6 controles), 30 E09. São 396 episódios E03–E09,
10 janelas, além de E01. A inicialização de cada cena, estabilização,
aquecimento de cinco chamadas VLA (sem executar ações), e coleta podem durar
muitas horas. O limite com --pilot é reduzido; não usar piloto para conclusões.
Os pares C0/C1 compartilham posições, seeds, fruta, pose nominal e ordem
alternada. E07 utiliza 10 referências nominais por fruta. Cada episódio
recria simulador, rules e gateway, evitando resíduo de filas e física.
Não existe fallback sintético quando um componente falha.

A campanha não sobrescreve diretórios. Se houver erro, consultar execution.log,
status.json e eventos. --fail-fast interrompe após episódio incompleto, sem
apagar registros; nova campanha requer nome novo. A tentativa interrompida não
é silenciosamente refeita. Caso a máquina desligue à força e active.json
permaneça, confira compose_project.json do diretório da campanha interrompida
e pare **somente o projeto de pesquisa** antes de remover results/experiments/active.json.
Em caso de dúvida, enviar o log e não apagar volumes nem pastas de dados.

## 4. Implementação dos ensaios e limites específicos

| Ensaio | Mecanismo | Observações |
|---|---|---|
| E01 | Mosquitto real em loopback de contêiner descartável, QoS 1, 1024 bytes, TLS com certificado local verificado | Os perfis sem TLS/sem autenticação não são expostos à rede. A versão do broker do ensaio é a distribuída pelo Debian do contêiner de ferramentas, distinta se necessário do broker original; registrar versão na homologação. |
| E02 | Eventos da pose do simulador, publicação MQTT identificada por sequência, aplicação no cache gateway, telemetria por sequência | É a medição da camada intermediária, NÃO o frame efetivamente renderizado por Godot. O erro contemporâneo é planar (m e graus), a idade é medida pela origem do snapshot. Usa janela de 100 ms e p95 por episódio. |
| E03 | PlantWorker perde todos os pacotes de dht001 após comando real; RuleService detecta ausência | Há uma condição experimental que desabilita o detector de perda (distinto da regra de controle de atuadores existente); a ação robótica é desabilitada. |
| E04 | Navegação e inspeção MQTT, verificação de tolerância/dwell e leitura do JPEG pela API gateway | Após chegada, imagem decodificável em até 10 s. Legibilidade requer revisão humana; sucesso final fica pendente até avaliação. |
| E05 | Mesma política GR00T, 3 frutas, 2 posições, mesmo controlador | Verifica contato físico com ator-alvo e elevação 5 cm sustentada 1 s em tempo simulado. Sem carry-assist experimental. A pose verdadeira serve apenas ao avaliador. |
| E06 | Waypoints de IK da posição NOMINAL do mapa, orientação e offsets fixos por fruta | O controlador é um baseline fixo, não usa pose real perturbada. Calibrar no piloto experiments/settings.json (tcp_offset_world_m, tcp_quaternion_wxyz_base opcional, alturas e velocidade); valores iniciais não foram ensaiados na GPU. |
| E07 | 5 graus adicionais de pitch óptico, fator 0,7 da iluminação | Não altera outras entradas; se API de iluminação/ambient ou limite de câmera não permitir, registra não executado. Exposição automática não é controlada/confirmada pela implementação. |
| E08 | Orion recebe configuração experimental de automação; detector de ausência aciona regras, comando MQTT e coleta; JPEG final lido do gateway | A meta de 180 s desde a injeção inclui navegação; verifica 1 tarefa e imagem em 10 s. A coleta é tarefa representativa, não reparo da falha. |
| E09 | Duplicata real com o mesmo ID e perda controlada da conexão MQTT local do robô durante navegação; reconexão após 10 s | Observa comandos, repouso físico e velocidades, não certifica segurança. Tolerâncias base <= 0,01 e juntas <= 0,05 em unidades do simulador; repouso de 1 s simulado. |

A deposição no recipiente não é automatizada pelo benchmark, ficando como
ensaio complementar futuro caso a tarefa completa seja calibrada; a métrica
primária é a coleta prevista na etapa 2. Não são introduzidas mudanças no
checkpoint ou no treinamento. A seed do servidor remoto não é garantida.
Metas, orientações e tolerâncias são as propostas no artigo; parâmetros do
C0 só devem ser ajustados no piloto e depois congelados.

## 5. Dados gerados e análise

Diretório: results/experiments/NOME/

    manifest.json             hashes, hardware, versões/configuração planejada
    config.snapshot.yaml      configuração de base preservada
    plan.json                 seeds, posições, ordem, IDs e condições
    compose_project.json      projeto e portas dedicados
    images.txt                imagens efetivamente utilizadas pelo Compose
    runtime/                  saída transitória da simulação isolada
    E05/<uuid>/
      trial.json              parâmetros da tentativa
      events_sim.jsonl        estado, chamadas de inferência, intervalos
      events_rules.jsonl      detecções, Orion, comandos automáticos
      events_gateway.jsonl    atualização aplicada ao cache
      events_client.jsonl     publicação/ACK, imagem baixada e observações
      execution.log           logs da execução
      status.json             resultado da coleta (não o sucesso robótico)
    E01/<uuid>/messages.csv    mensagens individuais
    E01/<uuid>/connections.csv
    image_review.csv          preencher legible=yes/no quando E04 tiver imagem
    analysis/
      events.jsonl            eventos brutos consolidados, sem edição
      trials.csv              resultados por tentativa, motivos e elegibilidade
      telemetry.csv           amostras sincronizadas E02 (gateway)
      state_agreement.csv     concordância da telemetria
      snapshots.csv           caminhos, tamanhos, SHA256 e revisão
      messages.csv            mensagens E01
      connections.csv         conexões E01
      metrics.csv             métricas por condição, ICs
      paired.csv              diferenças C1−C0 e perturbação−nominal
      E*.pdf / E*.png         gráficos gerados somente com dados disponíveis

O horário de cada evento é monotônico em ns e UTC em ns; o tempo simulado
é separado. Se os fingerprints dos relógios de contêineres divergirem,
a tentativa é sinalizada como instrumento não verificável. Taxas usam
denominadores explícitos; latências ausentes não são zero. A análise usa
quantis, IQR, Wilson, bootstrap, reamostragem por bloco para MQTT e pares
para comparações, McNemar exploratório. Inferência/movimento sobrepostos
são particionados em intervalos exclusivos quando todos os eventos existem;
incompletude não é convertida em soma artificial. A soma de medianas de
fases não é apresentada como mediana total.

Em E04, abrir os JPEGs indicados em image_review.csv e preencher legible
com yes ou no conforme o checklist do artigo; automático e humano são
separados. Recalcular após preencher:

    bash tasks.sh research-analyze campanha-principal

O comando usa a imagem de ferramentas construída anteriormente; não
reexecuta tentativas. Gráficos são PDF vetorial e PNG. A análise não inventa
gráficos para condições sem observações.

## 6. Verificações locais, arquivos e próximos passos

- 9 testes offline passaram: plano, piloto, pares, critério independente,
  partição temporal, sincronização, estatísticas, ausência de resultados
  fictícios e teste de geração de figuras com fixture sintética temporária.
- Compilação sintática Python, YAML e sintaxe tasks.sh verificados.
- Docker, o broker real, GR00T, ManiSkill e Godot não estavam disponíveis
  neste ambiente de edição: a execução real e os testes integrados da versão
  anterior devem ser rodados no computador do usuário. Não há dados reais
  junto à distribuição.
- Alterados: unified/common.py, main.py, missions.py, plant.py, rules.py;
  gateway/app.py; tasks.sh; README.md.
- Novos: unified/science.py, unified/science_baseline.py; experiments/
  (configuração, executor, transporte, análise, teste, Docker e Compose);
  docs/artigo/ (cópia do artigo aprovado e bibliografia), este guia.

Rodar regressões existentes no PC:

    bash tasks.sh test

Os testes offline adicionais podem também ser rodados com Python que possua
matplotlib: bash tasks.sh research-test. Os fixtures sintéticos são apenas
temporários, nunca entram no diretório de resultados.

Após a campanha e inspeções visuais, compacte somente o diretório da
campanha (sem .env, tokens ou modelos privados) e envie ao Chat para a etapa 4.
Verifique os logs antes de compartilhar, pois podem conter detalhes de execução
do ambiente local. Para retomar a estufa normal, bash tasks.sh up greenhouse-fruit.
