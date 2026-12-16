"""
============================================================================
 PEL 220 - Internet das Coisas e Gêmeos Digitais | Estufa simulada
 Centro Universitário FEI - Prof. Rafael Gomes Alves
----------------------------------------------------------------------------
 MODELO FÍSICO da estufa: o "mundo real" que os sensores medem e os
 atuadores mudam. A plataforma FIWARE não enxerga nada daqui; só recebe o
 que os dispositivos publicam.

 Mesmas equações e parâmetros de comum/estufa/modelo.py (estufa de 20 m²),
 com duas extensões:
   - três canteiros (A, B e C), cada um com a sua umidade do substrato e a
     sua válvula de irrigação, e plantas que transpiram em ritmos diferentes;
   - uma tela de sombreamento, que barra parte da radiação solar.

 Estado  x = [T, chi, theta_A, theta_B, theta_C]
   T      temperatura do ar interno                        [°C]
   chi    umidade absoluta do ar interno                   [g de vapor por m³]
   theta  umidade volumétrica do substrato de cada canteiro [m³/m³]

 Entradas (0 a 1): ventilador, tela e uma válvula por canteiro.
 Perturbação: clima externo sintético (dia típico, com nuvens).

 Balanços (por segundo), com fs = 1 - sombra * tela:
   C·dT/dt      = (UA + rho·cp·Q)·(T_ext - T) + max(0, f_abs·tau·fs·Rs·A - lambda·E)
   V·dchi/dt    = E - Q·(chi - chi_ext) - condensação
   Zr·dtheta/dt = irrigação - evapotranspiração - drenagem      (em cada canteiro)
 com Q = Q_inf + Q_vent·ventilador e E = soma da transpiração dos canteiros.

 Só a biblioteca padrão do Python.
============================================================================
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

RHO_AR = 1.2         # kg/m³
CP_AR = 1005.0       # J/(kg·K)
LAMBDA_VAP = 2450.0  # J/g, calor latente de vaporização


@dataclass(frozen=True)
class Parametros:
    """Estufa pequena: 20 m² de piso, cultivo em substrato (valores de comum/estufa)."""

    area: float = 20.0            # m², área de piso
    volume: float = 50.0          # m³, volume de ar
    capacidade: float = 1.0e6     # J/K, capacidade térmica efetiva (ar + estrutura)
    ua: float = 400.0             # W/K, perdas pela cobertura
    q_inf: float = 0.02           # m³/s, infiltração com tudo fechado
    q_vent: float = 0.6           # m³/s, vazão do ventilador
    tau: float = 0.70             # transmitância da cobertura à radiação solar
    f_abs: float = 0.90           # fração da radiação transmitida que é absorvida
    sombra: float = 0.60          # fração da radiação que a tela barra quando estendida
    k_e: float = 2.0e-4           # g/J, transpiração por energia solar incidente
    e_base: float = 0.02          # g/s, evaporação de base (noite)
    k_cond: float = 1.0 / 60.0    # 1/s, taxa de condensação do excesso de vapor
    zr: float = 0.10              # m, profundidade da zona radicular
    irrigacao: float = 12.0       # mm/h, lâmina aplicada com a válvula aberta
    k_dren: float = 2.0           # 1/h, drenagem acima da capacidade de campo
    theta_sat: float = 0.45       # m³/m³, saturação
    theta_cc: float = 0.35        # m³/m³, capacidade de campo
    theta_pmp: float = 0.10       # m³/m³, ponto de murcha permanente
    p_estresse: float = 0.5       # fração da água disponível sem estresse (FAO-56)

    canteiros: tuple | None = None

    @property
    def theta_critico(self) -> float:
        """Abaixo deste valor a planta começa a fechar os estômatos (transpira menos)."""
        return self.theta_cc - self.p_estresse * (self.theta_cc - self.theta_pmp)


@dataclass(frozen=True)
class Canteiro:
    nome: str            # "A", "B", "C"
    cultura: str         # só para a tela
    k_cultura: float     # transpiração relativa (1 = referência)
    theta_inicial: float


CANTEIROS = (
    Canteiro("A", "alface", 1.00, 0.29),
    Canteiro("B", "tomate", 1.25, 0.25),
    Canteiro("C", "manjericão", 0.85, 0.32),
)


@dataclass(frozen=True)
class Clima:
    """Condições externas em um instante."""

    t_ext: float     # °C
    ur_ext: float    # 0 a 1
    rs: float        # W/m², radiação solar global

    @property
    def chi_ext(self) -> float:
        return self.ur_ext * chi_sat(self.t_ext)


@dataclass
class Entradas:
    """O que os atuadores fazem DE FATO na estufa (um atuador com defeito não faz)."""

    ventilador: float = 0.0
    tela: float = 0.0
    valvulas: list[float] = field(default_factory=lambda: [0.0] * len(CANTEIROS))


def chi_sat(t: float) -> float:
    """Umidade absoluta de saturação [g/m³] pela equação de Tetens."""
    es = 610.78 * math.exp(17.27 * t / (t + 237.3))
    return 2.1674 * es / (t + 273.15)


def umidade_relativa(t: float, chi: float) -> float:
    return min(1.0, max(0.0, chi / chi_sat(t)))


def coef_estresse(theta: float, p: Parametros) -> float:
    """Ks do FAO-56: 1 sem estresse; cai linearmente até 0 no ponto de murcha."""
    return min(1.0, max(0.0, (theta - p.theta_pmp) / (p.theta_critico - p.theta_pmp)))


def clima_sintetico(t_s: float, nebulosidade: float) -> Clima:
    """Dia típico: mínima às 3 h, máxima às 15 h, sol das 6 h às 18 h."""
    hora = (t_s / 3600.0) % 24.0
    fase = math.sin(2 * math.pi * (hora - 9.0) / 24.0)
    t_ext = 22.0 + 6.0 * fase
    ur_ext = min(0.98, max(0.35, 0.75 - 0.20 * fase))
    sol = max(0.0, math.sin(math.pi * (hora - 6.0) / 12.0))
    return Clima(t_ext=t_ext, ur_ext=ur_ext, rs=850.0 * sol * nebulosidade)


def derivadas(x: list[float], u: Entradas, clima: Clima, p: Parametros) -> list[float]:
    t, chi, thetas = x[0], x[1], x[2:]
    fs = 1.0 - p.sombra * u.tela
    q = p.q_inf + p.q_vent * u.ventilador

    e_total = 0.0
    d_thetas = []
    beds = p.canteiros or CANTEIROS
    for i, c in enumerate(beds):
        a_i = p.area / len(beds)
        e_i = (p.k_e * clima.rs * fs * a_i * c.k_cultura * coef_estresse(thetas[i], p)
               + p.e_base / len(beds))                          # g/s
        e_total += e_i
        et = e_i / a_i * 3.6                                          # mm/h
        drenagem = p.k_dren * max(0.0, thetas[i] - p.theta_cc) * p.zr * 1000.0
        d_thetas.append((p.irrigacao * u.valvulas[i] - et - drenagem)
                        / (p.zr * 1000.0) / 3600.0)

    solar = p.f_abs * p.tau * fs * clima.rs * p.area
    sensivel = max(0.0, solar - LAMBDA_VAP * e_total)
    d_t = ((p.ua + RHO_AR * CP_AR * q) * (clima.t_ext - t) + sensivel) / p.capacidade
    condensacao = p.k_cond * p.volume * max(0.0, chi - chi_sat(t))
    d_chi = (e_total - q * (chi - clima.chi_ext) - condensacao) / p.volume
    return [d_t, d_chi, *d_thetas]


def passo(x: list[float], u: Entradas, clima: Clima, p: Parametros, dt: float) -> list[float]:
    """Runge-Kutta de 4ª ordem."""
    def soma(a, b, k):
        return [ai + k * bi for ai, bi in zip(a, b)]

    k1 = derivadas(x, u, clima, p)
    k2 = derivadas(soma(x, k1, dt / 2), u, clima, p)
    k3 = derivadas(soma(x, k2, dt / 2), u, clima, p)
    k4 = derivadas(soma(x, k3, dt), u, clima, p)
    novo = [xi + dt / 6 * (a + 2 * b + 2 * c + d) for xi, a, b, c, d in zip(x, k1, k2, k3, k4)]
    novo[1] = max(0.0, novo[1])
    for i in range(2, len(novo)):
        novo[i] = min(p.theta_sat, max(0.5 * p.theta_pmp, novo[i]))
    return novo


# Nebulosidade-alvo de cada modo de clima (1 = céu limpo)
MODOS_CLIMA = {"auto": 0.85, "sol": 1.0, "nublado": 0.30}


@dataclass
class Estufa:
    """Guarda o estado, o relógio simulado e o clima externo."""

    p: Parametros = field(default_factory=Parametros)
    hora_inicial: float = 9.0
    semente: int | None = None
    dt: float = 10.0                       # passo de integração [s simulados]

    def __post_init__(self) -> None:
        self.rng = random.Random(self.semente)
        self.t_s = self.hora_inicial * 3600.0
        self.modo_clima = "auto"
        self.nebulosidade = 0.85
        self.clima = clima_sintetico(self.t_s, self.nebulosidade)
        beds = self.p.canteiros or CANTEIROS
        self.u = Entradas(valvulas=[0.] * len(beds))
        self.x = [self.clima.t_ext + 1.0, self.clima.chi_ext,
                  *(c.theta_inicial for c in beds)]

    # -- leitura do estado -----------------------------------------------------
    @property
    def temperatura(self) -> float:
        return self.x[0]

    @property
    def umidade_relativa(self) -> float:
        return umidade_relativa(self.x[0], self.x[1])

    def umidade_solo(self, i: int) -> float:
        return self.x[2 + i]

    def estresse(self, i: int) -> float:
        """Ks do canteiro i: 1 = planta sem estresse hídrico, 0 = murcha."""
        return coef_estresse(self.x[2 + i], self.p)

    @property
    def radiacao_interna(self) -> float:
        """W/m² que chegam às plantas (é o que o LDR vê)."""
        return self.p.tau * (1.0 - self.p.sombra * self.u.tela) * self.clima.rs

    @property
    def hora(self) -> float:
        return (self.t_s / 3600.0) % 24.0

    @property
    def dia(self) -> int:
        return int(self.t_s // 86400.0)

    # -- comandos do simulador (não da plataforma) --------------------------------
    def ir_para_hora(self, hora: float) -> None:
        """Pula o relógio para a próxima vez em que for `hora` (o estado físico fica)."""
        alvo = self.dia * 86400.0 + hora * 3600.0
        if alvo <= self.t_s:
            alvo += 86400.0
        self.t_s = alvo
        self.clima = clima_sintetico(self.t_s, self.nebulosidade)

    # -- dinâmica ----------------------------------------------------------------
    def _atualizar_nebulosidade(self, dt: float) -> None:
        alvo = MODOS_CLIMA.get(self.modo_clima, 0.85)
        if self.modo_clima == "auto":
            # passeio aleatório com reversão à média (tempo de correlação ~30 min)
            a = math.exp(-dt / 1800.0)
            ruido = self.rng.gauss(0.0, 0.18) * math.sqrt(1 - a * a)
            self.nebulosidade = alvo + a * (self.nebulosidade - alvo) + ruido
        else:
            # o céu muda em ~10 min simulados
            a = math.exp(-dt / 600.0)
            self.nebulosidade = alvo + a * (self.nebulosidade - alvo)
        self.nebulosidade = min(1.0, max(0.25, self.nebulosidade))

    def avancar(self, duracao: float, u: Entradas) -> None:
        """Avança `duracao` segundos simulados com as entradas constantes."""
        self.u = u
        restante = duracao
        while restante > 1e-9:
            dt = min(self.dt, restante)
            self._atualizar_nebulosidade(dt)
            self.clima = clima_sintetico(self.t_s, self.nebulosidade)
            self.x = passo(self.x, u, self.clima, self.p, dt)
            self.t_s += dt
            restante -= dt
