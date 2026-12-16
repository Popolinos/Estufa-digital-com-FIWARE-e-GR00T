# ADR 001 — FIWARE para contexto e MQTT para operação
**Status:** adotada. **Alternativas:** armazenar tudo em um backend proprietário; enviar toda telemetria por HTTP. 
**Decisão:** IoT Agent JSON, Orion e Cygnus para contexto/histórico; MQTT com tópicos versionados para execução. 
**Consequência:** separa persistência da reação operacional e atende à disciplina; introduz mais serviços, credenciais e provisionamento.
