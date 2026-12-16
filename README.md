# Estufa Digital — PEL 220

Integração de Internet das Coisas (IoT), gêmeo digital e modelo Vision–Language–Action (VLA) para monitoramento e intervenção robótica em uma estufa **simulada**. Projeto acadêmico do Centro Universitário FEI.

## Problema

Como utilizar o contexto de sensores IoT para disparar intervenções de um robô guiado por visão e linguagem, sem um comando manual a cada ocorrência? A lacuna investigada é a integração de VLA com IoT: detectar anomalias na telemetria, decidir uma missão, executá-la e devolver evidência visual ao operador. A prova de conceito usa FIWARE, ManiSkill e GR00T, não uma estufa física.

## Iniciar tudo

Após clonar ou extrair o repositório, abra um terminal na sua raiz, em **Ubuntu Desktop 22.04 ou 24.04 (x86-64)** com driver NVIDIA funcional:

```bash
bash iniciar.sh
```

O instalador prepara as dependências ausentes, o Docker/Compose e o NVIDIA Container Toolkit (se necessário), cria credenciais locais, obtém o código oficial do GR00T, prepara os ambientes em containers, reutiliza ou baixa os pesos, sobe a infraestrutura e a estufa de frutas e abre a interface Godot. A primeira vez pode demorar bastante; as próximas reutilizam imagens, pesos e executáveis.

**Pré-requisitos:** internet para GitHub, Hugging Face e registries; permissões administrativas para instalar dependências; desktop Linux para o Godot; GPU NVIDIA e driver compatível já instalado. Reserve espaço amplo para as imagens e modelos (recomendação prática: 80 GB livres ou mais); para inferência e simulação simultâneas, recomendamos pelo menos 16 GB de VRAM, preferencialmente mais. Não se instala driver de vídeo nem se reinicia a máquina automaticamente.

**Acesso ao modelo:** aceite os termos de acesso ao [Cosmos-Reason2-2B](https://huggingface.co/nvidia/Cosmos-Reason2-2B) no Hugging Face. O instalador aproveita um token local ou solicita um token de leitura na primeira vez. Nunca coloque o token no Git. Pode haver pedidos de autorização `sudo` e de configuração do grupo Docker.

### Alternativas

| Comando | Finalidade |
| --- | --- |
| `bash iniciar.sh --infra` | Infraestrutura FIWARE, sem GPU/GR00T/Godot |
| `bash iniciar.sh --headless` | Modelo e simulação, sem abrir a janela Godot |
| `bash iniciar.sh --sem-vla` | Ambiente simulado sem servidor de política; sem coleta VLA |
| `bash iniciar.sh --mundo greenhouse` | Estufa original |
| `bash iniciar.sh --groot-only` | Servidor GR00T e imagem de simulação preparados para experimentos |
| `bash iniciar.sh --parar` | Parar containers do projeto, preservando volumes |
| `bash tasks.sh ps` | Ver estado dos serviços |
| `bash tasks.sh logs simulation rules gateway` | Acompanhar logs |
| `bash tasks.sh check-iot` | Diagnóstico da integração FIWARE (infra iniciada) |
| `bash tasks.sh check-stack` | Diagnóstico de ponta a ponta (estufa iniciada) |

Mais detalhes em [Instalação e diagnóstico](docs/instalacao.md).

## Arquitetura

- Simulador ManiSkill: estufa, ESP32 emulada, sensores, atuadores e robô móvel com braço e garra.
- MQTT Mosquitto, IoT Agent JSON, Orion Context Broker, Cygnus, MongoDB e MySQL: contexto corrente e histórico.
- Regras: monitoramento, alertas e prescrição de missão; executor: navegação, inferência GR00T e confirmação de coleta.
- Gateway e Godot: visualização do gêmeo, configuração e operação manual ou autônoma.

[Arquitetura completa](docs/arquitetura.md) · [Modelo de dados](docs/modelo-dados.md) · [Canvas do gêmeo](docs/gemeo-digital.md)

## Avaliação e reprodução

A campanha fornecida tem 26 episódios: E03 (6), E05 (12), E08 (8). Entre as condições relevantes, foram observadas 2/2 detecções, 7/12 coletas isoladas e 4/6 intervenções autônomas completas. E10 compara horizontes 1, 3 e 8 na coleta de banana (30 tentativas por horizonte); **planejado, sem resultados fornecidos**.

Para reproduzir as figuras e as duas tabelas numéricas do artigo **a partir dos dados já coletados**, sem GR00T:

```bash
bash reproduzir.sh
```

Para executar novos experimentos, feche a demonstração e siga [docs/experimentos.md](docs/experimentos.md). O arquivo [dados/campanha_reduzida_analysis.zip](dados/campanha_reduzida_analysis.zip) contém a exportação de análise original; os CSVs usados pelo manuscrito ficam em `artigo/dados/`.

## Documentação da entrega

| Documento | Conteúdo |
| --- | --- |
| [Arquitetura](docs/arquitetura.md) | Componentes, protocolos e fluxos |
| [Decisões](docs/decisoes/) | ADRs e alternativas |
| [Dispositivos](docs/dispositivos.md) | Catálogo, amostras, atuadores |
| [Modelo de dados](docs/modelo-dados.md) | Tipos, relacionamentos, diagramas |
| [Gêmeo digital](docs/gemeo-digital.md) | Canvas, limites e sincronização |
| [Experimentos](docs/experimentos.md) | Protocolos, dados, figuras e tabelas |
| [Modelo de ameaças](docs/modelo-ameacas.md) | STRIDE, fronteiras, testes e lacunas |
| [Demonstração](docs/demonstracao.md) | Roteiro e campo para o vídeo da entrega |
| [Proposta atualizada](docs/proposta.pdf) | Proposta do projeto |
| [Artigo](artigo/main.tex) | LaTeX, bibliografia, figuras, dados e PDF de prévia |
| [Compose](docker-compose.yml) | Infraestrutura e perfis de execução |

A prévia PDF do artigo está em [artigo/artigo_previa.pdf](artigo/artigo_previa.pdf). Para o formato institucional, use o template FEI conforme [artigo/LEIA-ME.md](artigo/LEIA-ME.md).

## Publicação acadêmica

O pacote não contém pesos de terceiros (baixados no início), segredos, caches, nem histórico Git. Após validar o smoke test, adicionar o endereço do repositório e o vídeo de demonstração, publique a versão e crie a tag `entrega-final`. Instruções: [publicar no GitHub](docs/publicacao.md).

## Limites

As avaliações são de laboratório em simulação. A revisão exata do GR00T usada na coleta histórica não estava no export. O instalador resolve e registra a revisão usada na primeira instalação, mas uma repetição pode divergir em latência e resultado; não é uma reprodução bit a bit do ensaio original. A instalação completa com GPU deve ser validada no computador de destino.
