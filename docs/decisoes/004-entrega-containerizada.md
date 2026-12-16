# ADR 004 — Inicialização local e dependências externas
**Status:** adotada para a entrega. **Alternativas:** exigir GR00T instalado no host; distribuir pesos no Git.
**Decisão:** Compose e instalador idempotente, upstream NVIDIA e pesos baixados sob demanda, cache local e credenciais ignoradas no Git. Registro de revisão real no primeiro uso.
**Consequência:** uma entrada para replicação e menos configuração manual, mas requer acesso à internet, driver e aceitação de termos externos. A revisão exata da campanha anterior é desconhecida. A execução GPU do novo instalador ainda precisa de homologação.
