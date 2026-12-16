# Etapa 5 — consolidação e revisão final

## Entrega

Pacote independente com código acumulado das etapas 1–4, README final, roteiro de homologação e instrumentos passivos de diagnóstico. A entrega encerra as cinco etapas de desenvolvimento planejadas; não equivale à aprovação de testes no equipamento alvo.

### Revisão transversal

| Item | Decisão / estado |
|---|---|
| Stack 1 | Preservados broker, Orion, IoT Agent, tenant, payloads legados, catálogo original e histórico; 18 dispositivos após expansão de três para seis setores |
| Stack 2 | Preservados mundo principal, amigável e referência, Google Robot, controlador, câmera 320×256, PolicyClient, navegação diferencial, poses e retenção assistida |
| GR00T | Externa por decisão do usuário; host/porta YAML; versão real do servidor não confirmada |
| Godot | Cliente desktop local; não replica a física; GLB exportado uma vez por run, estados pelo gateway WebSocket |
| Missões | Pick Up único + pose transporte, manual/autônomo; inspeção visual separada |
| Configuração | YAML central + .env; contratos e mapas permanecem em arquivos específicos |
| Segurança | MQTT autenticado e ACL, token do operador, loopback para portas publicadas, lease, deduplicação, timeout |
| Otimização | Uma instância física, sem JPEG contínuo da visão geral, threads separadas, snapshots e filas limitadas |

### Mudanças desta etapa

- README de instalação do zero em três comandos, uso diário, parada, remoção e recuperação; documentação antiga preservada em `docs/README_ETAPA4.md`.
- `docs/HOMOLOGACAO.md`: checklist end-to-end, teste das falhas, autonomia, cancelamento, comparação de desempenho e demonstração acadêmica.
- `infrastructure/doctor/observe.py`: monitor passivo por janela, sem publicação MQTT, sem ocupar a sessão do operador; reporta amostras do run atual, contagem, Hz, payload p95/máximo, RTF e p95 observado das métricas da política. Não armazena malhas ou transforms completos. `check-stack` verifica também `/health`, manifesto autenticado e presença das entidades IoT no Orion. O teste não certifica ingestão de cada medida, nem valida todos os campos do schema; `check-iot` e testes de contrato continuam separados.
- ACL do usuário `doctor` ampliada somente para leitura dos tópicos necessários; sem permissão para publicar comandos/lease. Credenciais de diagnóstico são passadas ao container de ferramentas. Token de acesso local é necessário para consultar o manifesto autenticado; não é enviado ao stdout.
- `tasks.sh`: `check-stack [SECONDS]`, `bench [SECONDS]`, `reload SERVICE` e confirmação explícita da saída bem-sucedida do provisionador antes de iniciar a integração. `reload` recria mounts de configuração sem rebuild, evitando ler inode antigo após edição atômica de arquivo. Recriar simulação perde estado físico em andamento.
- `.env.example`: nome de projeto padrão `estufa-digital-final` para instalação isolada; permite preservar dados antigos mantendo `.env` e nome anteriores. As tags internas de imagens das etapas anteriores são mantidas para reaproveitar cache.
- `config.yaml`: seção `diagnostics`, janela de verificação de 20 s e de benchmark de 60 s; duração configurável no YAML ou CLI (5–300 s, limite operacional para limitar recursos).
- Gateway: liberação da sessão antes de aguardar a limpeza de tarefas assíncronas, inclusive se o transporte cancelar a conexão. Durante a revisão ocorreu uma falha intermitente de cancelamento no teste WebSocket; após o ajuste a suíte passou e o teste isolado passou cinco vezes consecutivas. A estabilidade real permanece pendente.
- Quatro testes novos do monitor passivo e ACL/Compose. Correção anterior `libxext6` permanece incorporada.

Nenhum parâmetro do controlador físico, posição da câmera, modelo ambiental ou critério de sucesso da política foi alterado nesta etapa.

## Matriz de aceite — o que foi e não foi validado

| Requisito | Teste local | Aceite runtime |
|---|---|---|
| Contrato MQTT e catálogo de 18 dispositivos | Schemas, mocks e compatibilidade passaram | MQTT real, publicação Orion e ACL pendentes |
| Orquestração e portas | YAML e Bash válidos, portas loopback verificadas | Build e inicialização completos no Ubuntu pendentes |
| Configuração sem rebuild | Comando reload implementado; validação sintática | Recriação e aplicação de limiar real pendentes |
| Separação de frequências | Mocks e arquitetura revisada | Benchmark com Godot lento/fechado pendente |
| Falhas, regras e inspeção | Matemática/estados testados | Alertas reais, resolução e evidência no Godot pendentes |
| UI moderna/3D | Fixture GLB e conversão testados no Python | GDScript, importação da cena real, UX e FPS pendentes |
| Robustez | Testes de deduplicação, cancelamento e lease com mocks | Broker real e perdas de conexão pendentes |
| Pick Up e transporte | Lógica e baseline numérico testados | Agarramento físico, alcance e retenção pendentes |
| Diagnóstico GPU | Dockerfile corrigido, sintaxe validada | CUDA/Vulkan/SAPIEN no host alvo pendentes nesta versão |

## Riscos e lacunas remanescentes

- GROOT_REF=main não fixa revisão; os submódulos são obtidos do checkout escolhido. A disponibilidade dos assets/dependências e compatibilidade com o servidor real precisam ser verificadas. Fixar commit verificado, não inventar hash. Tags de terceiros também não são digests imutáveis.
- O exportador GLB não reproduz todas as texturas, overlays e tipos de malhas do SAPIEN. O manifesto registra avisos. Instancing/LOD automáticos não implementados. Godot não foi executado nesta revisão.
- Motor ambiental porta o núcleo, mas previsão de 60 minutos e gráficos detalhados de erro originais permanecem pendentes. O histórico legado é preservado; subscrições específicas de todas as novas entidades e retenção temporal automática não estão concluídas. Editor de regra utiliza JSON validado.
- A base é diferencial cinemática, não simulação individual de tração/motores das rodas. Retenção física assistida e poses exigem validação no motor real. Uma política de manipulação não garante diagnóstico visual nem reparo ambiental.
- Sem persistência de pose/missão ou spool durável de ACKs; cache tem capacidade finita. Não reinicie o mundo para editar regras se quiser preservar estado. Apenas um operador de controle ativo. A GPU compartilhada pode influenciar desempenho de todos os módulos.
- Métricas de benchmark amostradas não equivalem à totalidade das inferências; ACK p95 e FPS exigem coleta adicional do operador. O `check-stack` verifica disponibilidade e entidades registradas, não substitui teste funcional.
- Não há execução de Docker, Godot, SAPIEN, Vulkan ou GR00T real no ambiente desta entrega. O projeto é candidato à homologação; os valores de FPS e VRAM continuam metas/estimativas.

## ASSUMPTION:

- Ubuntu 24.04 com Docker Engine/Compose v2 e NVIDIA Toolkit configurados, mesmo servidor GR00T e imagem base funcional quando possível. Godot desktop conforme versão declarada no anexo, sem assumir instalação no host.
- Seis setores independentes no modelo ambiental, área/volume do Stack 1 preservados; culturas A–C repetidas em D–F. Inspeção padrão na fileira 1, falhas globais na mesa 1/fileira 1. Parâmetros configuráveis.
- Manutenção encerra após agarramento/elevação e pose de transporte; sem entrega obrigatória. Uma tentativa automática por alerta, sem coleta simultânea. O modo inicial é manual.
- Configuração das autorizações por regra persistida em Orion tem precedência sobre YAML. Um mundo e um operador ativos por vez; interface web baseline apenas para diagnóstico isolado.
- Metas de desempenho e reserva de VRAM são estimativas de engenharia. Diagnóstico passivo com janela inicial de 20 s (quatro intervalos ambientais nominais) e benchmark de 60 s; altere a janela se a publicação ambiental for mais lenta.
- Instalação nova usa volumes próprios. Reutilização de dados depende de preservar nome Compose e credenciais. GR00T externa permanece fora da rotina de exclusão.

## Como validar localmente

Siga `README.md` e `docs/HOMOLOGACAO.md`. Registre saídas de `doctor`, `check-iot`, `check-groot`, `test`, `ui-check`, `check-stack` e benchmark. Confirme visualmente navegação, câmera, agarramento e alertas; anote resultados na ficha. Não avance para automação sem homologar Pick Up manual. A validação do contrato, testes unitários e os testes no computador alvo são evidências diferentes.
