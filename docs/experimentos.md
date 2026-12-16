# Avaliação experimental e reprodução

A campanha reduzida analisada é a fonte de evidência da entrega. Ela possui 26 episódios encerrados, semente de campanha 22003, condições e sementes por episódio. E10 é a extensão planejada, sem dados reais fornecidos.

| Ensaio | Desenho | Critério | Resultado histórico |
| --- | --- | --- | --- |
| E03 | Normal, perda com detector ativo e perda com detector desativado; 2 cada | Alerta esperado em perda ativa; ausência nos controles | 2/2 sensibilidade; 0/2 falsos alarmes no detector ativo |
| E05 | Maçã, banana e berinjela × posição fixa/deslocada × 2 | Coleta confirmada pelo simulador dentro do limite | 7/12 (58,3%) |
| E08 | 2 missões com falha ativa por fruta; 2 controles | Alerta, ordem, chegada, coleta confirmada e imagem | 4/6 (66,7%) missões completas; controles sem missão |
| E10 | Banana, 30 cenários emparelhados × horizontes de ação 1, 3, 8 | Mesmo critério de coleta do E05 | 90 tentativas planejadas; sem resultados |

E03 avalia diagnóstico; E05 isola manipulação; E08 integra cadeia de intervenção. E10 investiga o trade-off entre frequência de inferência e correção visual. A meta de sucesso de coleta e integração é 80%; a campanha histórica não a atingiu. Os intervalos de Wilson de 95% são descritivos diante da amostra pequena. Ver [artigo](../artigo/main.tex) para condições, tempos e ameaças à validade.

## Reproduzir os resultados históricos (sem GPU)

Da raiz:

```bash
bash reproduzir.sh
```

O comando regenera PDFs em `artigo/figuras/` e CSV + linhas LaTeX de resultados em `artigo/tabelas/`, a partir dos registros já incluídos. Usa ambiente Python em Docker, sem acessar GR00T. Para Python local com as dependências instaladas, use `bash reproduzir.sh --local`.

| Saída | Comando individual (a partir de artigo/, Python preparado) |
| --- | --- |
| arquitetura.pdf, metodologia.pdf | `python3 diagramas.py` |
| E03_deteccao.pdf, E03_tempos.pdf | `python3 graficos.py` |
| E05_frutas.pdf, E05_curva_inferencia.pdf, E05_execucao.pdf | `python3 graficos.py` |
| E08_etapas_curva.pdf, E08_frutas.pdf, E08_cronologia.pdf, E08_execucao.pdf | `python3 graficos.py` |
| Tabelas de desfechos e latências da seção de resultados | `python3 tabelas.py` |

As linhas LaTeX reproduzidas são incluídas diretamente por `main.tex`. Para compilar, siga [artigo/LEIA-ME.md](../artigo/LEIA-ME.md).

Origem: `dados/campanha_reduzida_analysis.zip` preserva a exportação com CSVs e eventos brutos; `artigo/dados/` contém CSVs e seleção de eventos usados nos painéis. Os JPEGs originais não acompanharam o export; as dimensões, os hashes e eventos de decodificação estão disponíveis. Não há verificação humana de legibilidade.

## Executar novos episódios

Encerre a simulação interativa e o Godot antes de começar, para não disputar GPU. Prepare o servidor e imagem de simulação:

```bash
bash tasks.sh stop
bash iniciar.sh --groot-only
bash tasks.sh research pilot-professor --pilot --execute --fail-fast
```

O piloto reduz as repetições e não é incorporado à campanha principal. Depois, em uma campanha distinta:

```bash
bash tasks.sh research campanha-professor --execute --fail-fast
```

O perfil padrão reduzido executa E03, E05 e E08. Para o E10:

```bash
bash tasks.sh research banana-horizonte --only E10 --execute --fail-fast
```

Sem `--execute`, apenas planeja. Cada campanha tem nome único, dados em `results/experiments/NOME/` e relatório parcial atualizado. Consulte `partial/index.html` durante a coleta. Para reconstruir relatórios após interrupções:

```bash
bash tasks.sh research-report campanha-professor
bash tasks.sh research-analyze campanha-professor
```

A execução de E10 alterna a ordem dos horizontes e preserva condições iniciais emparelhadas. O gerenciador altera `groot.inference.n_action_steps` na configuração efetiva de cada tentativa. A política é remota ao simulador; sementes locais não controlam necessariamente a aleatoriedade do servidor. O instalador registra os metadados atuais em `results/runtime-manifest.json`; novas campanhas os copiam quando disponíveis. Compare configurações, versão e GPU, e mantenha os dados brutos.

Veja os protocolos originais em [ARTIGO_CAMPANHA_REDUZIDA.md](ARTIGO_CAMPANHA_REDUZIDA.md) e [EXPERIMENTO_E10.md](EXPERIMENTO_E10.md).

## Ilustrações didáticas

Imagens conceituais, não provas da execução: [E03](figuras/E03_Deteccao_de_falhas.png), [E05](figuras/E05_Coleta_com_GR00T.png), [E08](figuras/E08_Intervencao_autonoma.png), [E10](figuras/E10_Horizonte_de_acao_banana.png).
