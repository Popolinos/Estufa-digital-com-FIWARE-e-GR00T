# Estufa Digital | PEL 220

O documento principal é `main.tex`. Os PDFs na pasta `figuras/` já estão prontos para a compilação. Os scripts Python são opcionais.

## Uso no Overleaf

1. Importe este ZIP como um projeto ou extraia seus arquivos na pasta principal de uma cópia do projeto FEI. Preserve a estrutura de pastas.
2. Selecione `main.tex` e pdfLaTeX. Para usar a formatação institucional, mantenha `tcc.cls` e os arquivos auxiliares do projeto FEI na raiz. Nesse modo, o manuscrito usa a classe original e Biber. Ao trocar de formato, recompile do zero.
3. Sem a classe, o documento usa automaticamente a prévia em duas colunas com BibTeX. A prévia serve para leitura e conferência. A paginação, o estilo das referências e a capa podem mudar ao carregar a classe FEI.

A edição de referência manteve o título, a autoria e o professor. O e-mail genérico de Caio foi omitido na capa. Para incluí-lo, edite a primeira ocorrência do comando `\email`. A bibliografia veio da versão reduzida do projeto e contém 21 entradas citadas. A conferência de chaves não substitui uma revisão bibliográfica externa.

## Compilação local

Com a classe FEI e suas dependências, use os comandos abaixo.

```bash
pdflatex main.tex
biber main
pdflatex main.tex
pdflatex main.tex
```

Na prévia independente, substitua apenas o segundo comando por `bibtex main`.

## Dados e painéis

A campanha contém 26 episódios elegíveis de E03, E05 e E08. O E10 tem 90 tentativas planejadas. Não foram estimados resultados para esse ensaio. A entrega das quatro imagens em E08 foi avaliada pelos eventos de decodificação e metadados dos arquivos. Os JPEGs não acompanharam a exportação de análise.

A pasta `dados/` traz os três CSVs de tentativas, indicadores e imagens, além de uma seleção dos eventos originais. Os dois diagramas e as nove figuras de resultados são PDFs vetoriais. Os 15 gráficos da análise foram redesenhados em português, com todos os pontos de cada grupo pequeno visíveis e distinção entre os controles e as missões. Os PDFs de origem estão em `dados/originais/` para conferência.

| Figura no artigo | Dados ou gráficos de origem |
| --- | --- |
| 1 | Arquitetura do programa |
| 2 | Desenho de E03, E05, E08 e E10 |
| 3 | E03_matriz e E03_sucesso |
| 4 | E03_latencia e E03_cronologia |
| 5 | E05_sucesso e E05_latencia |
| 6 | E05_conclusao e E05_inferencia |
| 7 | E05_decomposicao |
| 8 | E08_funil e E08_conclusao |
| 9 | E08_sucesso e E08_latencia |
| 10 | E08_cronologia com exemplos de sucesso e falha |
| 11 | E08_decomposicao |

Os gráficos de E08 do artigo separam as seis missões previstas dos dois controles. As barras de execução medem o intervalo da recepção da ordem à coleta verificada. Os percentuais de tempo foram calculados pela soma dos intervalos de cada categoria dividida pelo tempo acumulado de execução dos sucessos do ensaio. A ordem dos sucessos segue o arquivo de tentativas. As cronologias omitem mensagens de preparação ou limpeza que não pertencem à tarefa.

## Regenerar os PDFs vetoriais

Para regenerar os esquemas e painéis, rode na raiz deste projeto, com Python 3.10 ou superior, os comandos abaixo.

```bash
python -m pip install matplotlib reportlab
python diagramas.py
python graficos.py
python tabelas.py
```

Os scripts usam a fonte DejaVu Sans fornecida pelo Matplotlib. Os dados incluídos permitem reconstruir as figuras da campanha analisada. Conserve separadamente a exportação integral com os eventos brutos para análises de outros desfechos.
