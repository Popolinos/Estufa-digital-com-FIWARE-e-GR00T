# E10 — Influência do horizonte de ação do GR00T na coleta de banana

**Patch incremental sobre a campanha reduzida da etapa 3** (E03/E05/E08).
Não reinstala a estufa, não altera config.yaml nem .env e não modifica
os resultados anteriores. A campanha reduzida continua com 26 episódios;
o E10 é selecionado explicitamente. O modo normal conserva o comportamento
original (inclusive o valor de pick_n_action_steps).

## Plano e variável experimental

| n_action_steps | Posição nominal | Posição deslocada | Total |
|---:|---:|---:|---:|
| 1 | 15 | 15 | 30 |
| 3 | 15 | 15 | 30 |
| 8 | 15 | 15 | 30 |
| **Total** | **45** | **45** | **90** |

Usamos a mesma banana da mesa 4, linha 1, e o critério físico E05:
preensão da banana certa, elevação ≥5 cm e retenção ≥1 s simulado,
em até 60 s desde o comando. O orçamento de ações segue a configuração
real congelada. Cada uma das 30 condições é testada em todos os
horizontes (mesma seed e deslocamento; 15 condições nominais, 15
deslocadas até ±2 cm por eixo). As seis permutações de ordem dos horizontes
ocorrem cinco vezes. A cena é recriada a cada tentativa e as cinco chamadas
de aquecimento ficam fora da janela de avaliação. O servidor externo
pode não ser determinístico mesmo com seed local igual.

**Detalhe importante:** o caminho pick usa pick_n_action_steps para
sobrescrever n_action_steps. No E10 ambos são definidos em memória,
e o cliente registra o horizonte aceito pelo servidor, o horizonte
efetivamente usado, as ações decodificadas e executadas. O servidor deve
anunciar horizonte de predição >= 8 e modalidades compatíveis; se não
aceitar H=8, o piloto falhará explicitamente, não reduzirá o valor.

## Instalação e piloto

Na pasta Estufa_Digital **já atualizada com o patch reduzido da etapa 3**:

    unzip -o ~/Downloads/Estufa_Digital_Patch_Artigo_E10.zip -d .
    bash tasks.sh stop

Planejar, sem iniciar contêineres:

    bash tasks.sh research banana-horizonte --only E10

Resultado esperado: E10=90; horizontes 1, 3 e 8: 30 cada.

Antes da campanha integral, executar o piloto de três episódios:

    bash tasks.sh research pilot-e10 --only E10 --pilot --execute --fail-fast

Verifique se os três episódios têm horizonte efetivo comprovado.
Uma falha de coleta física do piloto pode ser um resultado válido;
o importante para a homologação é que o tratamento tenha sido aplicado
e as métricas registradas. Se houver falha de inicialização, modalidade
ou horizonte incompatível, envie o execution.log do episódio. Não conte
os três pilotos na amostra científica.

## Executar as 90 tentativas

Após homologar o piloto:

    bash tasks.sh research banana-horizonte --only E10 --execute --fail-fast

Não rode campanhas simultâneas. Os nomes são únicos e os dados não são
sobrescritos. O tempo total depende de GPU, reinicializações, aquecimentos
e resultados; 90 episódios podem demorar mais de uma hora. O timeout de
60 s é por tarefa, não por criação de cena ou campanha. --fail-fast
interrompe em falha de coleta/infraestrutura, não em falha física de
manipulação. Se interrompido, preserve os resultados; não há retomada
automática no mesmo nome.

## Acompanhar durante a coleta

Abra em outro terminal:

    xdg-open results/experiments/banana-horizonte/partial/index.html

A página se atualiza após cada tentativa encerrada (e o navegador
recarrega a cada 30 s). A seção E10 mostra os três tratamentos,
denominadores, intervalos, falhas, pendências e incompletudes.
Gráficos de publicação são atualizados após 30, 60 e 90 episódios
(com blocos completos), além da possibilidade de análise sob demanda:

    bash tasks.sh research-report banana-horizonte
    bash tasks.sh research-analyze banana-horizonte

Campos relevantes em trials.csv:
- n_action_steps, effective_n_action_steps, pair_id, seed, position,
  offset_xy, initial_object_position, initial_base_pose;
- success, pick_verified, outcome, reason, eligible;
- task_duration_s (até encerramento), response_s (coleta verificada
  em sucesso), actions_executed;
- inference_calls_started, inference_calls, inference_censored_calls,
  inference_total_s (chamadas concluídas), inference_observed_s (tempo
  de inferência observado dentro da tarefa, inclusive parcela censurada).
- collection_status e status indicam pendências, protocolos incompletos
  ou dados inválidos; não são confundidos com fracassos observados.

Arquivos principais:
- partial/E10_resumo.csv e analysis/E10_resumo.csv: os três horizontes,
  contagens, taxas, IC95% de Wilson e medianas.
- analysis/trials.csv, metrics.csv, paired.csv, events.jsonl.
- analysis/E10_sucesso.pdf/png, E10_sucesso_posicao, E10_tempo_coleta,
  E10_duracao, E10_chamadas, E10_inferencia_acumulada, E10_acoes,
  E10_conclusao. Figuras aplicáveis são geradas quando há dados.
- paired.csv: diferenças pareadas de taxa e tempo e IC exploratório.

Para entregar ao assistente:

    cd results/experiments/banana-horizonte
    zip -r ../../../Resultados_E10.zip analysis partial manifest.json plan.json config.snapshot.yaml

Os resultados dos E03/E05/E08 anteriores permanecem separados e devem
ser preservados. O adendo LaTeX está em docs/artigo/experimento_e10.tex.
Insira a subseção após E08 e atualize a descrição geral para quatro
ensaios, 26 + 90 episódios definitivos; não há resultados novos fabricados.

## Validação

20 testes offline, incluindo planejamento pareado, 15/15 condições,
sobrescrita dos dois parâmetros, validação/decodificação do horizonte,
incompatibilidade, métricas, tentativas censuradas, dados incompletos,
relatório incremental e geração de figuras, passaram com fixtures
temporárias. Docker, GPU, ManiSkill e o servidor GR00T real não foram
executados aqui. Homologue o piloto antes da coleta real.
