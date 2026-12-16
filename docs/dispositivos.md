# Dispositivos e interfaces

Todos os dispositivos físicos abaixo são **emulados** na instalação entregue. O catálogo canônico é [catalog.json](../infrastructure/fiware/catalog.json); seus 18 IDs correspondem ao contrato MQTT. As seis bancadas têm sensores de solo e válvulas individualizados.

| IDs | Tipo NGSI-v2 | Telemetria abreviada |
| --- | --- | --- |
| dht001 | AirSensor | t: temperatura (°C), h: umidade relativa (%) |
| ldr001 | LightSensor | l: iluminância (lux) |
| solo001–006 | SoilSensor | m: fração de umidade do solo (0 a 1), a: ADC |
| vent001 | Fan | s: estado ON/OFF |
| tela001 | ShadeScreen | s: estado ON/OFF |
| valv001–006 | IrrigationValve | s: estado ON/OFF |
| met001 | WeatherStation | t, h e r: radiação solar |
| gw001 | Gateway | c: hora local simulada, hr: hora, d: dia, x: escala temporal |

Ventilador, tela e válvulas aceitam comandos `on` / `off`. O robô tem telemetria e comandos próprios no contrato operacional, não integra a contagem dos 18 dispositivos. As cenas incluem estufa original e de frutas (maçã, banana, berinjela).

## Mensagens

Exemplo didático de telemetria legada, tópico `/json/pel220/dht001/attrs`:
```json
{"t": 24.8, "h": 66.2}
```

A amostra canônica `pel220/v1/environment/sample/dht001` inclui os campos `v`, `run_id`, `seq`, `ts`, `device_id`, `env_time_s`, `clock_epoch`, `sample_seq` e `values`. A separação entre relógio simulado e tempo de execução permite interpretar acelerações do ambiente e delays de comunicação.

- Comandos FIWARE: `/pel220/{device_id}/cmd`; retorno: `/json/pel220/{device_id}/cmdexe`.
- Comandos de missão: `pel220/v1/commands/{operator_id}`; ACK: `pel220/v1/acks/{command_id}`.
- Alertas: `pel220/v1/alerts/{alert_id}`; estados da missão: `pel220/v1/mission/state`.

O [contrato versionado](../contracts/topics.yaml) define QoS, retenção, publicadores e assinantes; o [JSON Schema](../contracts/mqtt.schema.json) define a validação. NGSI-v2 usa serviço `fei` e caminho `/pel220`; IDs em formato URN não significam uso de NGSI-LD. Cadências, limites e escala do ambiente são parametrizados em `config.yaml`.
