"""
============================================================================
 PEL 220 - Internet das Coisas e Gêmeos Digitais | Estufa simulada
 Centro Universitário FEI - Prof. Rafael Gomes Alves
----------------------------------------------------------------------------
 OS DOZE DISPOSITIVOS da estufa: cada sensor e cada atuador é um dispositivo
 do IoT Agent e, portanto, uma entidade no Orion.

   sensores    dht001             DHT22: temperatura e umidade do ar
               ldr001             LDR: luminosidade sobre as plantas
               solo001..solo003   sensor capacitivo de umidade do solo (A, B, C)
               met001             estação meteorológica do lado de fora (novo)
               gw001              gateway da estufa: o relógio local (novo)
   atuadores   vent001            ventilador (exaustor)
               tela001            tela de sombreamento
               valv001..valv003   válvula de irrigação de cada canteiro

 Os dois novos existem para o gêmeo digital (Godot): a estação diz o que
 acontece lá fora (a perturbação) e o gateway diz que horas são NA ESTUFA.
 Com a simulação acelerada (60x), o relógio da estufa não é o da parede, e
 regras de horário ("sombra das 11h às 15h") precisam do relógio dela.

 Falam MQTT exatamente como a ESP32 simulada da Aula 7 (chave pel220):
   medidas    publica  /json/pel220/<device_id>/attrs    {"t": 27.4, "h": 61.2}
   comandos   assina   /pel220/<device_id>/cmd           {"on": ""}
   resultado  publica  /json/pel220/<device_id>/cmdexe   {"on": "OK - ventilador ligado"}

 Este arquivo também gera os corpos das requisições de provisionamento (as
 mesmas que a coleção do Postman envia).
============================================================================
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .fisica import CANTEIROS, Entradas, Estufa

ESTUFA_ID = "urn:ngsi-ld:Greenhouse:001"
ESTUFA_TIPO = "Greenhouse"

# Calibração nominal do sensor de solo (comum/estufa/sensores.py): ADC = SECO - INCLINACAO·theta
ADC_SECO = 3000.0
ADC_INCLINACAO = 3778.0
LUX_POR_W_M2 = 120.0

FALHAS_SENSOR = ("nenhuma", "travado", "pico", "deriva")
FALHAS_ATUADOR = ("nenhuma", "defeito")      # defeito: aceita o comando, mas não age


@dataclass
class Dispositivo:
    device_id: str
    entidade: str
    tipo: str                       # tipo da entidade no Orion
    nome: str                       # rótulo na tela
    modelo: str
    papel: str                      # "sensor" ou "atuador"
    atributos: list[tuple[str, str, str]]   # (object_id, nome NGSI, tipo NGSI)
    canteiro: int | None = None
    # --- estado em tempo de execução ---
    provisionado: bool = False      # o IoT Agent conhece este device_id?
    entidade_iota: str | None = None  # entity_name que o IoT Agent tem para ele
    energia: bool = True            # desligado = não publica nem responde
    falha: str = "nenhuma"
    ligado: bool = False            # atuadores: estado do relé
    ultima_carga: dict | None = None
    ultima_pub: float | None = None  # relógio da parede (epoch, s)
    _travado: dict | None = field(default=None, repr=False)
    _inicio_falha: float | None = field(default=None, repr=False)

    # --- tópicos -------------------------------------------------------------
    def topicos(self, chave: str) -> dict:
        t = {"attrs": f"/json/{chave}/{self.device_id}/attrs"}
        if self.papel == "atuador":
            t["cmd"] = f"/{chave}/{self.device_id}/cmd"
            t["cmdexe"] = f"/json/{chave}/{self.device_id}/cmdexe"
        return t

    # --- provisionamento -----------------------------------------------------
    def corpo_provisionamento(self, chave: str) -> dict:
        estaticos = [{"name": "refGreenhouse", "type": "Relationship", "value": ESTUFA_ID},
                     {"name": "deviceModel", "type": "Text", "value": self.modelo}]
        if self.canteiro is not None:
            estaticos.append({"name": "bed", "type": "Text",
                              "value": CANTEIROS[self.canteiro].nome})
        corpo = {
            "device_id": self.device_id,
            "apikey": chave,
            "entity_name": self.entidade,
            "entity_type": self.tipo,
            "transport": "MQTT",
            "attributes": [{"object_id": o, "name": n, "type": t} for o, n, t in self.atributos],
            "static_attributes": estaticos,
        }
        if self.papel == "atuador":
            corpo["commands"] = [{"name": "on", "type": "command"},
                                 {"name": "off", "type": "command"}]
        return corpo

    # --- falhas --------------------------------------------------------------
    def definir_falha(self, falha: str, t_s: float) -> str:
        validas = FALHAS_SENSOR if self.papel == "sensor" else FALHAS_ATUADOR
        if falha not in validas:
            return f"falha desconhecida: {falha}"
        self.falha = falha
        self._travado = None
        self._inicio_falha = t_s if falha != "nenhuma" else None
        return "OK"

    # --- atuadores -----------------------------------------------------------
    def executar(self, comando: str) -> str:
        """Aciona o atuador e devolve o texto do resultado (vai para <comando>_info).

        O Orion recusa < > " ' = ; ( ) nos valores: nada disso no texto.
        """
        verbos = {"vent": ("ventilador ligado", "ventilador desligado"),
                  "tela": ("tela estendida", "tela recolhida"),
                  "valv": ("valvula {} aberta", "valvula {} fechada")}[self.device_id[:4]]
        if comando not in ("on", "off"):
            return "ERRO - comando desconhecido"
        self.ligado = comando == "on"
        texto = verbos[0] if self.ligado else verbos[1]
        if self.canteiro is not None:
            texto = texto.format(CANTEIROS[self.canteiro].nome)
        return "OK - " + texto

    def efeito(self) -> float:
        """Quanto o atuador age de fato (0 a 1)."""
        if not self.ligado or not self.energia:
            return 0.0
        if self.falha == "defeito":
            return 0.2 if self.device_id.startswith("valv") else 0.0   # válvula entupida
        return 1.0

    # --- leitura dos sensores ------------------------------------------------
    def ler(self, estufa: Estufa, rng: random.Random, escala: float = 1.0) -> dict:
        """Medida que o dispositivo publicaria agora, com ruído e a falha ativa.

        `escala` só serve ao gateway: quantos segundos da estufa passam por segundo real.
        """
        if self.papel == "atuador":
            return {"s": "ON" if self.ligado else "OFF"}
        if self.device_id.startswith("gw"):
            # O relógio não tem ruído nem falha de medida; só a energia o cala.
            h = estufa.hora
            return {"c": f"{int(h):02d}:{int((h % 1) * 60):02d}", "hr": round(h, 4),
                    "d": estufa.dia, "x": escala}
        if self.falha == "travado" and self._travado is not None:
            return dict(self._travado)

        horas = (estufa.t_s - (self._inicio_falha or estufa.t_s)) / 3600.0
        pico = self.falha == "pico" and rng.random() < 0.15
        sinal = rng.choice((-1.0, 1.0))

        if self.device_id.startswith("dht"):
            t = estufa.temperatura + rng.gauss(0.0, 0.15)
            h = 100.0 * estufa.umidade_relativa + rng.gauss(0.0, 1.2)
            if pico:
                t += sinal * rng.uniform(6.0, 12.0)
            if self.falha == "deriva":
                t += 0.5 * horas
            carga = {"t": round(t, 1), "h": round(min(100.0, max(0.0, h)), 1)}
        elif self.device_id.startswith("met"):
            t = estufa.clima.t_ext + rng.gauss(0.0, 0.2)
            h = 100.0 * estufa.clima.ur_ext + rng.gauss(0.0, 1.5)
            r = estufa.clima.rs * (1.0 + rng.gauss(0.0, 0.02))
            if pico:
                t += sinal * rng.uniform(6.0, 12.0)
            if self.falha == "deriva":
                t += 0.5 * horas
            carga = {"t": round(t, 1), "h": round(min(100.0, max(0.0, h)), 1),
                     "r": int(round(max(0.0, r)))}
        elif self.device_id.startswith("ldr"):
            lux = LUX_POR_W_M2 * estufa.radiacao_interna * (1.0 + rng.gauss(0.0, 0.03))
            if pico:
                lux += sinal * rng.uniform(5000.0, 15000.0)
            if self.falha == "deriva":
                lux -= 800.0 * horas              # poeira sobre o sensor
            carga = {"l": int(round(max(0.0, lux)))}
        else:                                    # solo
            adc = (ADC_SECO - ADC_INCLINACAO * estufa.umidade_solo(self.canteiro)
                   + rng.gauss(0.0, 12.0))
            if pico:
                adc += sinal * rng.uniform(300.0, 600.0)
            if self.falha == "deriva":
                adc += 40.0 * horas              # eletrodo oxidando: "seca" aos poucos
            adc = int(min(4095, max(0, round(adc))))
            carga = {"m": round((ADC_SECO - adc) / ADC_INCLINACAO, 3), "a": adc}

        if self.falha == "travado":
            self._travado = dict(carga)
        return carga


def catalogo() -> dict[str, Dispositivo]:
    """Os doze dispositivos da estufa, na ordem em que aparecem na tela."""
    lista = [
        Dispositivo("dht001", "urn:ngsi-ld:AirSensor:001", "AirSensor", "Ar (DHT22)", "DHT22",
                    "sensor", [("t", "temperature", "Number"), ("h", "humidity", "Number")]),
        Dispositivo("ldr001", "urn:ngsi-ld:LightSensor:001", "LightSensor", "Luz (LDR)", "LDR",
                    "sensor", [("l", "illuminance", "Number")]),
    ]
    for i, c in enumerate(CANTEIROS):
        lista.append(Dispositivo(
            f"solo00{i + 1}", f"urn:ngsi-ld:SoilSensor:00{i + 1}", "SoilSensor",
            f"Solo {c.nome}", "capacitivo v1.2", "sensor",
            [("m", "soilMoisture", "Number"), ("a", "adc", "Number")], canteiro=i))
    lista += [
        Dispositivo("vent001", "urn:ngsi-ld:Fan:001", "Fan", "Ventilador", "exaustor 30 cm",
                    "atuador", [("s", "state", "Text")]),
        Dispositivo("tela001", "urn:ngsi-ld:ShadeScreen:001", "ShadeScreen", "Tela de sombra",
                    "tela 60 por cento", "atuador", [("s", "state", "Text")]),
    ]
    for i, c in enumerate(CANTEIROS):
        lista.append(Dispositivo(
            f"valv00{i + 1}", f"urn:ngsi-ld:IrrigationValve:00{i + 1}", "IrrigationValve",
            f"Válvula {c.nome}", "solenoide 12 V", "atuador", [("s", "state", "Text")],
            canteiro=i))
    lista += [
        Dispositivo("met001", "urn:ngsi-ld:WeatherStation:001", "WeatherStation",
                    "Estação externa", "estação meteorológica", "sensor",
                    [("t", "temperature", "Number"), ("h", "humidity", "Number"),
                     ("r", "solarRadiation", "Number")]),
        Dispositivo("gw001", "urn:ngsi-ld:Gateway:001", "Gateway", "Gateway (relógio)",
                    "gateway com RTC", "sensor",
                    [("c", "localTime", "Text"), ("hr", "hour", "Number"), ("d", "day", "Number"),
                     ("x", "timeScale", "Number")]),
    ]
    return {d.device_id: d for d in lista}


def entradas(disp: dict[str, Dispositivo]) -> Entradas:
    """Converte o estado dos atuadores no que a física recebe."""
    return Entradas(
        ventilador=disp["vent001"].efeito(),
        tela=disp["tela001"].efeito(),
        valvulas=[disp[f"valv00{i + 1}"].efeito() for i in range(len(CANTEIROS))],
    )


def entidade_estufa() -> dict:
    """A estufa em si: contexto estático, criado direto no Orion (como a sala K501)."""
    return {
        "id": ESTUFA_ID,
        "type": ESTUFA_TIPO,
        "name": {"type": "Text", "value": "Estufa FEI"},
        "area": {"type": "Number", "value": 20},
        "beds": {"type": "StructuredValue",
                 "value": [{"bed": c.nome, "crop": c.cultura} for c in CANTEIROS]},
        "location": {"type": "geo:json",
                     "value": {"type": "Point", "coordinates": [-46.5793, -23.7245]}},
    }


TIPOS = ("Greenhouse", "AirSensor", "LightSensor", "SoilSensor", "Fan", "ShadeScreen",
         "IrrigationValve", "WeatherStation", "Gateway")
