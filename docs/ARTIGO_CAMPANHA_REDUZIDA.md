# Estufa Digital — artigo científico: campanha reduzida

**Versão:** revisão das etapas 2 e 3 sobre Final 1.5.2.
Escopo confirmado: E03 (detecção de falhas), E05 (coleta por GR00T), E08
(intervenção autônoma). Os outros seis testes continuam disponíveis no
programa, mas não integram a campanha nem o artigo reduzido.

## 1. Aplicar o patch

Se uma campanha anterior estiver rodando, encerre-a pelo terminal (Ctrl+C)
e aguarde a saída/encerramento de seus contêineres. Não apague diretórios em
results/experiments; eles guardam os resultados já coletados.

Na pasta Estufa_Digital:

    unzip -o ~/Downloads/Estufa_Digital_Patch_Artigo_Etapa3_Reduzida.zip -d .
    bash tasks.sh stop

Este patch é incremental: aplique-o por cima do primeiro patch da etapa 3,
a versão que Luís já testou. Em uma instalação somente Final 1.5.2, aplique
antes o patch da etapa 3 anterior. Não substitui config.yaml, .env,
.env.example ou experiments/settings.json, nem limita o modo normal da
estufa.

## 2. Recuperar os resultados antigos sem repetir a simulação

Liste os nomes dos diretórios de campanhas:

    ls results/experiments/

Se a campanha anterior se chamava campanha-principal:

    bash tasks.sh research-report campanha-principal

Abra:

    xdg-open results/experiments/campanha-principal/partial/index.html

O comando é executado em Python padrão no Linux, sem Docker, sem GPU,
sem iniciar a estufa e sem alterar eventos brutos. Ele lê plan.json e
os status.json já encerrados. Dados com coleta incompleta são identificados;
episódios ainda não finalizados ficam pendentes. Funciona com o primeiro
patch da etapa 3. Gráficos científicos das tentativas já encerradas podem
ser recalculados sem simulação (usa a imagem science-tools já construída):

    bash tasks.sh research-analyze campanha-principal

Os pilotos e a campanha parcial anterior devem ser preservados em
diretórios separados; não entram na amostra nova.

## 3. Executar a campanha reduzida

Verificar o plano (nenhum contêiner é iniciado):

    bash tasks.sh research campanha-reduzida

Deverá mostrar:

    Profile: short
    {"E03": 6, "E05": 12, "E08": 8}

Executar a coleta:

    bash tasks.sh research campanha-reduzida --execute --fail-fast

Pode explicitar --short ou --only E03,E05,E08, mas não é necessário.
O nome precisa ser novo; não sobrescreve a campanha anterior.
--fail-fast para a campanha se ocorrer uma falha de coleta/infraestrutura,
preservando dados anteriores. Uma tentativa VLA validamente observada
que não consegue pegar o objeto é um resultado negativo, não um motivo
para interromper o plano. Não correr duas campanhas simultaneamente.

| Ensaio | Condições | Total |
|---|---|---:|
| E03 | 2 normais + 2 com perda de pacotes + 2 com detector desabilitado | 6 |
| E05 | 3 frutas × 2 condições de pose (nominal/deslocada) × 2 repetições | 12 |
| E08 | 3 frutas × 2 intervenções automáticas + 1 controle normal + 1 controle com detector desabilitado | 8 |
| | **Total** | **26** |

A seleção está em experiments/short_profile.json e a seed de campanha é
22003 (diferente da anterior). As configurações da estufa, os limites de
60 s para coleta isolada e 180 s para o fluxo integrado, os critérios físicos
de coleta e as janelas do detector não foram afrouxados. Com P=5 s e H=20 s
da configuração distribuída, E03 inclui estabilização de 30 s e janelas
de 50 s de observação e recuperação; E08 inclui estabilização e navegação.
Planeja-se uma duração aproximada de uma hora. Não há garantia: builds,
criação da cena, aquecimento de VLA, ACKs, condições de GPU e timeouts
podem fazê-la exceder uma hora. Não existe corte arbitrário por duração
que desbalanceie a amostra.

Para voltar ao plano anterior dos nove experimentos, use --full
explicitamente. Para outros subconjuntos, exemplo:

    bash tasks.sh research campanha-mqtt --full --only E01

Amostras e seeds devem permanecer congeladas durante a coleta definitiva.

## 4. Visualizar durante a execução

Em outro terminal:

    xdg-open results/experiments/campanha-reduzida/partial/index.html

A página HTML é autônoma, atualiza a cada 30 segundos e recebe dados
atomicamente após cada episódio encerrado. Mostra barras de progresso,
proporções com denominadores e IC95%, latências, métricas por experimento
e estado/motivo de cada tentativa. Não requer servidor web nem conexão.
Os CSVs são gravados em formato com vírgula separadora e valores numéricos
com ponto decimal; importar com essas opções no LibreOffice/Excel.

    results/experiments/campanha-reduzida/
        manifest.json
        plan.json
        config.snapshot.yaml
        E03/<id>/...                 evidência bruta
        E05/<id>/...
        E08/<id>/...                 JPEGs quando disponíveis
        partial/
            index.html               painel atualizado por tentativa
            progress.csv             contagens e tempo medido
            trials.csv               uma linha por tentativa planejada
            metrics.csv              métricas observadas
            E03_trials.csv
            E03_metrics.csv
            E05_trials.csv
            E05_metrics.csv
            E08_trials.csv
            E08_metrics.csv
        analysis/                    figuras PNG/PDF e CSVs consolidados

Ao finalizar cada tipo de ensaio, e ao encerrar a campanha, o analisador
gera os gráficos publicados em analysis/. Se quiser gerá-los manualmente
em qualquer momento, use research-analyze; ele processa apenas coletas
encerradas e espera uma análise automática concorrente terminar. Não usa
os arquivos de uma tentativa em andamento. O painel parcial não precisa
esperar análise completa; em caso de interrupção os relatórios já gravados
permanecem. É possível reconstruí-los com research-report.

Figuras principais: E03_matriz, E03_sucesso, E03_latencia, E03_cronologia;
E05_sucesso, E05_latencia, E05_inferencia, E05_conclusao; E08_funil,
E08_sucesso, E08_latencia, E08_cronologia. Gráficos sem observações para
proporções/latência aplicáveis são omitidos, nunca preenchidos com zeros.

## 5. Interpretação e entrega

- E03: contagens da matriz de confusão, sensibilidade, falso alarme,
  precisão, F1 (se definidos), disparos com detector desabilitado e tempos.
- E05: coleta física da fruta correta, com elevação mínima de 5 cm e
  retenção por um segundo simulado; taxa global e por fruta/posição.
- E08: detecção, despacho, chegada, coleta e imagem final decodificável
  disponível no gateway. O sucesso integrado exige todas as etapas nos
  limites previstos. Os dois controles negativos são separados dos seis
  casos positivos.
- Intervalos de Wilson para proporções e estatística descritiva;
  n pequeno, sem comprovação de superioridade, confiabilidade industrial,
  robustez generalizada nem eficácia de reparo real. O transporte da fruta
  ao recipiente não é parte do desfecho primário.
- Tentativas incompletas não entram automaticamente no denominador; suas
  contagens e razões ficam visíveis, inclusive para discussão de viés.
  Uma falha de tarefa observada com protocolo válido conta como falha.

Quando terminar, para enviar os resultados reais da campanha ao assistente:

    cd results/experiments
    zip -r ../../Resultados_Artigo_Reduzido.zip campanha-reduzida -x '*/runtime/*'

A cópia revisada da etapa 2 está em docs/artigo/main_etapa2_reduzida.tex
e docs/artigo/referencias_etapa2_reduzida.bib. Mantenha os dois arquivos no
mesmo projeto do Overleaf, junto do template original tcc.cls e dos recursos
do artigo; não foi alterado o template. Os nomes E03/E05/E08 foram
preservados por rastreabilidade. O arquivo BibTeX mantém todas as 21
referências do material anterior (21 chaves citadas, nenhuma ausente).

## 6. Validação da revisão

12 testes offline passaram: plano original e curto, piloto, seeds/pares,
predicado físico, tempos, sincronização, métricas, relatório incremental,
separação de tentativas pendentes/incompletas e geração de gráficos com
fixtures temporárias. Sintaxe Bash/Python e integridade do ZIP validadas.
O ambiente de edição não possui o Docker/GPU/ManiSkill/GR00T da estufa,
nem o template tcc.cls/Biber para compilar o manuscrito real; validação
integrada e compilação do template ficam pendentes no PC/Overleaf.
Não há dados experimentais inventados na distribuição.
