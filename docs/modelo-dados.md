# Modelo de dados

O contexto FIWARE é NGSI-v2; as entidades representam a estufa, dispositivos, regras, alertas e estado lógico do robô. Os tópicos operacionais mantêm o vínculo entre execução, ordem e eventos por identificador. O catálogo, JSON Schema e provisionador têm precedência sobre os esquemas didáticos.

## 1. Estufa e setores
![Estufa, setores e dispositivos](figuras/01_Estufa_Setores_Dispositivos.png)

## 2. Telemetria
![Telemetria MQTT e NGSI](figuras/02_Telemetria_MQTT_NGSI.png)

## 3. Regras, alertas e missões
![Regras e missões](figuras/03_Regras_Alertas_Robo_Missoes.png)

## 4. Contexto e histórico
![Contexto e histórico](figuras/04_Contexto_e_Historico.png)

O Orion utiliza MongoDB para contexto; o Cygnus recebe notificações para registro histórico no MySQL. O export experimental coleta eventos e métricas associados a episódios, separados do banco operacional. Os diagramas são modelos explicativos e não DDL de bancos relacionais.
