# Modelo de ameaças — STRIDE

Escopo: laboratório local em simulação, não produção industrial. Ativos: telemetria e configuração, estado e comandos do robô, credenciais MQTT e de operação, contexto e histórico, modelo e imagens.

```mermaid
flowchart LR
  O["Operador / Godot"] -->|token e loopback| G["Gateway"]
  subgraph B["Fronteira Docker da aplicação"]
    G <--> M["Broker autenticado + ACL"]
    M <--> S["Simulador / executor"]
    M <--> R["Regras"]
    M <--> F["FIWARE e bancos"]
  end
  S -->|rede VLA / token| V["GR00T"]
  V -->|download inicial / HTTPS| H["Hugging Face"]
```

| Categoria | Ameaça prioritária | Defesa existente | Evidência e lacuna |
| --- | --- | --- | --- |
| S — falsificação | Publicador ou operador não autorizado | Autenticação Mosquitto, ACL por usuário/tópico, token HTTP/WS | `test_auth_init_and_acl`, `test_authenticated_http_and_websocket`; testes de contrato/configuração, não auditoria do broker em produção |
| T — adulteração | Comando inválido, duplicado, atrasado ou de execução antiga | JSON Schema, IDs, TTL e deduplicação, verificação de run_id | `test_admission_dedup_reject_and_manual_mode`, `test_expired_command_and_wrong_run`; não há assinatura ponta a ponta |
| R — repúdio | Negar autoria de missão | IDs correlacionam comando, ACK e estados; logs experimentais | `test_reliable_mission_transitions_not_coalesced`; registro não é prova criptográfica de autoria |
| I — informação | Vazamento de imagem, credencial ou contexto | Token gateway, portas loopback, bancos internos, credenciais locais não versionadas | `test_authenticated_http_and_websocket`, `test_versions_and_local_bindings`; tráfego MQTT interno sem TLS, não houve ensaio de confidencialidade |
| D — indisponibilidade | Perda de sensor, de comando, saturação de fila ou modelo | Detector de lacunas, lease, limites de fila/tamanho, timeout e descarte de ações tardias | E03 detectou perdas; `test_disconnect_and_lease_fail_safe`, `test_gateway_reliable_overflow_and_session_expiry`; saturação e falha completa de broker não ensaiadas na campanha |
| E — elevação | Cliente somente leitura publicar ordens | ACL por tópico, admissão de comandos e condições de automação | `test_passive_doctor_acl_and_compose`, `test_gateway_admission_schema_lease_and_ack`; ataque de escalada real não ensaiado |

Os nomes acima referenciam testes presentes em `tests/`. Execute `bash tasks.sh test` com a infraestrutura Docker disponível. Os testes automatizados são evidência de requisitos de implementação, não de segurança integral. O E08 verifica controles de automação, não uma ofensiva STRIDE.

## Pontos únicos de falha e operação sem rede

O host, GPU, Docker, broker, servidor de política e gateway são pontos únicos de falha. Uma perda entre operador e executor deve invalidar a sessão/lease e interromper ações tardias conforme a admissão; o efeito físico não foi ensaiado. Sem internet após o cache, o funcionamento local pode ser possível com dependências e pesos completos, mas não foi homologado em modo totalmente isolado. Sem rede local Docker não há garantia de disponibilidade da cadeia. Desabilite automação/pare os containers; não use em equipamento físico.

## Antes de produção

Autenticação individual e TLS/mTLS, autorização granular da política, segmentação de rede verdadeira, logs invioláveis, monitoramento de volume, limites de capacidade e testes de intrusão; segurança funcional independente do VLA (limites de velocidade/força, intertravamentos, parada de emergência). Revise as licenças dos modelos e mantenha imagens e dependências atualizadas. Docker é acesso privilegiado: só conceda seu grupo a usuários confiáveis.
