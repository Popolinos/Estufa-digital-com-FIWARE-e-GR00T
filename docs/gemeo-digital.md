# Canvas do gêmeo digital

| Campo | Preenchimento |
| --- | --- |
| Propósito | Observar a estufa, diagnosticar perda de telemetria e desencadear uma intervenção robótica orientada por visão e linguagem. |
| Objeto representado | Estufa de seis bancadas, sensores ambientais, atuadores, robô e objetos manipuláveis. O objeto de referência é uma planta simulada em ManiSkill, não infraestrutura agrícola física. |
| Representação digital | Cena 3D em Godot, GLB exportado, estados móveis, sensores, regras, alertas, estados da política e imagens. |
| Entrada | MQTT de telemetria e estado; parâmetros, eventos de falha, comandos e consulta de contexto. |
| Saída | Estados atualizados, alertas, comandos de navegação/coleta, ACKs, resultado e evidência visual. |
| Sincronização | Mensagens assíncronas contêm identidade de execução, sequência e tempos; o gateway replica estado e rejeita eventos de execuções antigas. |
| Atuação bidirecional | Operador altera parâmetros/aciona missões; regras podem acionar automaticamente o executor dentro dos limites definidos. |
| Usuário | Operador, pesquisador e professor avaliador. |
| Valor | Rastrear o caminho sensor–decisão–ação e estudar a integração IoT–VLA. |
| Fidelidade e limites | Física e sensores são modelos; não houve comparação com medições físicas. Visão exibida e observação da política não são necessariamente a mesma câmera. |
| Validação | E03, E05 e E08 na campanha registrada; E10 planejado. |
| Maturidade | Protótipo de laboratório simulado; estimativa TRL 4 para integração de software, não certificação nem TRL de sistema agrícola físico. |

A confirmação de coleta vem do simulador, e a imagem é evidência ao operador. Não se afirma sincronização com uma réplica física real ou latência de sincronização quantificada. A perda de enlace, regras conflitantes e segurança física exigem validação adicional.
