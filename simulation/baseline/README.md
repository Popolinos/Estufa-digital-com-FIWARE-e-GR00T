# Estufa ManiSkill V1.4

Google Robot, GR00T externa, três mundos, base diferencial cinemática e câmera livre. Instalação independente da V1.3.

## 1. Instalação e conexão GR00T

Linux com NVIDIA, Docker Compose e NVIDIA Container Toolkit. Verifique:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

Extraia o ZIP e abra o terminal na pasta do `docker-compose.yml`. Edite `configs/groot.yaml`:

```yaml
server:
  host: host.docker.internal
  port: 5555
  timeout_ms: 30000
  token_env: GROOT_API_TOKEN
```

Use o mesmo host/IP que funcionava anteriormente (`host.docker.internal` se a GR00T estiver na máquina do Docker, IP se remota). Não use `localhost` para servidor externo ao container. O YAML é relido por tarefa. Se houver token, use `.env` (modelo `.env.example`). Mantenha seu servidor GR00T existente. Exemplo de inicialização no repositório NVIDIA compatível:

```bash
uv run python gr00t/eval/run_gr00t_server.py --model-path nvidia/GR00T-N1.7-SimplerEnv-Fractal --embodiment-tag SIMPLER_ENV_GOOGLE --use-sim-policy-wrapper
```

A porta 5555 deve ficar acessível somente à rede confiável. O build novo baixa dependências e assets; fixe `GROOT_REF` no `.env` se precisar reproduzir a revisão do servidor.

## 2. Iniciar do zero

Execute um perfil por vez:

| Perfil | URL |
|---|---|
| `reference` | http://localhost:9998 |
| `greenhouse` | http://localhost:9999 |
| `greenhouse-friendly` | http://localhost:9997 |

```bash
docker compose --profile greenhouse-friendly up --build -d
docker compose --profile greenhouse-friendly logs -f
```

Ou substitua `greenhouse-friendly` por `reference` ou `greenhouse`. Ctrl+C sai dos logs. Abra o endereço, pressione Ctrl+F5 e aguarde READY.

## 3. Atualização rápida (opcional)

Se já tem a imagem V1.3, na pasta antiga:

```bash
docker compose --profile reference --profile greenhouse --profile greenhouse-friendly down
```

Na pasta nova, configure `configs/groot.yaml` e copie somente o `.env` se houver token:

```bash
docker image inspect estufa-maniskill:v1.3 --format '{{.Id}}'
docker build --pull=false -f Dockerfile.update -t estufa-maniskill:v1.4 .
docker compose --profile greenhouse-friendly up -d --no-build
```

Para uma imagem anterior compatível, informe `--build-arg BASE_IMAGE=estufa-maniskill:v1.2` no comando de build. Se não tiver imagem anterior, siga a instalação do zero. Não copie os mapas ou `robot.yaml` antigos.

## 4. Operar e transportar

1. Selecione mesa/fileira e **Ir à fileira**; aguarde READY.
2. Clique **Pose inicial do braço**, depois **Abrir garra**, se não estiver carregando objeto.
3. Envie `Pick up the orange cylinder` e aguarde confirmação.
4. Clique **Pose transporte**, aguarde READY. O TCP sobe até a altura mínima configurada, preservando a orientação da garra. A ação exige um objeto já agarrado.
5. Selecione outra fileira e **Ir à fileira**. Não use Reset nem Abrir garra no trajeto.
6. Envie a instrução de posicionamento. Para `Place the cylinder on the table`, use critério Manual e pare quando concluir. Para soltura simples, use `Release the object` com critério Soltar objeto.

**Pose inicial** recupera exatamente os sete alvos articulares medidos na inicialização. **Pose transporte** usa IK com máscara de sete juntas, sem comandar a cabeça/câmera, dedos ou base. Ambas mantêm os setpoints de fechamento dos dedos. A navegação também não sobrescreve os setpoints da garra e só ressincroniza o controlador do braço.

Nas estufas, a retenção assistida (`manual.carry_assist: true`) usa uma restrição rígida temporária SAPIEN entre TCP e objeto, criada somente após detectar agarramento real, sem teletransportar o objeto. Mantém-se durante a navegação e poses; é removida antes da primeira ação da próxima VLA ou ao abrir a garra/resetar. A política volta a controlar a garra normalmente. O diagnóstico mostra objeto transportado/retenção ativa, independentemente do destino. O ambiente de referência não usa retenção assistida. É um recurso de simulação, não uma garantia de retenção física real nem de ausência de colisões.

**Mapas:** 24 objetos por estufa, na linha antes ocupada pelas plantas voltadas ao corredor. Na original foram removidas as plantas próximas e adicionada uma superfície sólida; a Friendly já tinha somente a linha traseira e seus cilindros foram deslocados para as posições da linha dianteira. Alvos e base alinhados no mesmo X, com a câmera original intacta. Verifique a imagem enviada à GR00T antes de executar. A visibilidade e o alcance ainda precisam de validação física; objetos vizinhos ainda podem aparecer.

**Câmera livre:** arraste com botão esquerdo (orbitar), direito/Shift (pan), scroll (zoom). Botões Seguir robô e Visão geral. Não altera a câmera da GR00T. Reset recria o mundo inteiro. Parar interrompe ações futuras (RPC em andamento pode aguardar timeout).

## 5. Ajustes YAML

- `configs/groot.yaml`: `n_action_steps: 2`, `max_actions: 240`, `confirmation_steps: 6`. Ajustáveis sem rebuild.
- `configs/robot.yaml`: `manual.transport_tcp_z_base_m: 1.12`, `transport_speed_rad_s: 0.35`, `carry_assist: true`; configuração da garra e desempenho. Reinicie o serviço após editar. A altura é relativa à base; se IK falhar, ajuste a altura. Não há trajetória anticolisão completa.
- `configs/greenhouse_map.yaml` e `greenhouse_friendly_map.yaml`: alvos, poses de trabalho e aproximação. A altura do objeto no mapa deve acompanhar a altura da bancada/cilindro. Reinicie após editar.
- Logs CSV em `results/`.

## 6. Parar, reiniciar e excluir

Substitua o perfil conforme necessário:

```bash
docker compose --profile greenhouse-friendly ps -a
docker compose --profile greenhouse-friendly logs --tail=100
docker compose --profile greenhouse-friendly stop
docker compose --profile greenhouse-friendly start
docker compose --profile greenhouse-friendly restart
```

Excluir containers e imagem deste projeto:

```bash
docker compose --profile reference --profile greenhouse --profile greenhouse-friendly down --remove-orphans
docker image rm estufa-maniskill:v1.4
```

Depois exclua a pasta se não precisar dos YAML e resultados. Não remove GR00T externa nem outros projetos.

## 7. Testes e API

```bash
docker compose --profile greenhouse-friendly stop
docker compose --profile greenhouse-friendly run --rm greenhouse-friendly python -m pytest -q
docker compose --profile greenhouse-friendly run --rm greenhouse-friendly python -m scripts.smoke --world greenhouse-friendly
docker compose --profile greenhouse-friendly start
```

API Python (na raiz do projeto, com serviço ativo):

```python
from robot.api import GreenhouseRobot
robot = GreenhouseRobot('http://localhost:9997')
robot.go_to_table(1, 1)
robot.wait()
robot.arm_initial()
robot.wait()
robot.open_gripper()
robot.wait()
robot.execute_vla('Pick up the orange cylinder')
result = robot.wait(timeout=600)
if result['success']:
    robot.arm_transport()
    robot.wait()
    robot.go_to_table(2, 1)
    robot.wait()
    robot.execute_vla('Place the cylinder on the table', success_mode='manual')
```

## Limitações da V1.4

18 testes locais de lógica aprovados. Docker, SAPIEN real, a restrição entre TCP e objeto, visibilidade, alcance, colisões e inferência GR00T não foram executados aqui. Base diferencial cinemática, sem dinâmica das rodas. Retenção assistida não atua durante inferência/execução VLA; a política pode soltar o objeto. O posicionamento dos objetos e a altura de transporte devem ser homologados com a câmera original. Não há garantia de visibilidade exclusiva de um único objeto nem de sucesso da VLA. Linux recomendado.
