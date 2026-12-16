# Estufa Digital — Final 1.2

Correções após a gravação de 12/12/2026. Compatível com a instalação Final 1.1 (inclusive com o patch Godot aplicado).

## Atualização rápida (recomendada)

Feche o Godot e certifique-se de que não há missão em execução. No terminal, dentro da **pasta atualmente utilizada** do Estufa Digital:

```bash
cp -a godot godot.backup-1.2
cp -a unified unified.backup-1.2
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_2.zip -d .
bash tasks.sh up greenhouse
bash tasks.sh godot
```

O caminho do ZIP acima pressupõe que ele foi salvo em `~/Downloads`. O patch não contém `.env`, `config.yaml`, mapas ou volumes. O endereço GR00T, credenciais, caminho Godot e parâmetros existentes são preservados. A tarefa `up` reconstrói as camadas alteradas e reinicia os serviços necessários; reaproveita a imagem base do ManiSkill se ela ainda estiver instalada. **Não executar `delete --yes`.** O reinício do simulador reinicializa a cena, os sensores e as falhas virtuais (não apaga o histórico ou o banco de contexto). O servidor GR00T continua externo.

Para instalar do zero, use o ZIP completo e o Quickstart do README.

## Verificações

```bash
bash tasks.sh ps
bash tasks.sh ui-check
bash tasks.sh check-scene
bash tasks.sh check-rules
```

- `check-scene` mostra quantos avisos o exportador produziu e agrupa suas causas. Espera-se a volta do piso, bancadas e demais primitivas; zero avisos é o objetivo. Se houver avisos, envie a saída.
- `check-rules` consulta o Orion diretamente e também por meio do gateway, sem imprimir tokens. Mostra regras habilitadas, estado ativo e automação. Se falhar, envia o HTTP real, não somente o 500 genérico. Se não houver regras de exemplo, execute `bash tasks.sh provision`, que é idempotente e não sobrescreve regras existentes.

## Testar uma falha real

Mantenha a automação robótica em modo manual durante este teste. No Godot, em Ambiente, selecione o sensor `solo004`, a falha `packet_loss`, probabilidade **1.0**, duração 0, e clique em Ativar falha. O ACK `fault_applied` confirma que a falha foi configurada, não que o motor já detectou a anomalia. Com `packet_loss_real_s=20`, o alerta é esperado após cerca de 20 s de ausência de amostras; a duração efetiva depende da frequência e do último pacote. O setor D deve aparecer em Alertas. Remova a falha ao terminar.

Alternativa no terminal:

```bash
bash tasks.sh fault solo004 packet_loss on 1
bash tasks.sh fault solo004 packet_loss off
```

Execute o segundo comando **depois de observar o alerta**. Para um atuador travado, selecione `valv006`, injete `stuck_actuator`, ligue a válvula em Ambiente e observe o estado reportado ON e o alerta de consistência. Com relógio ×60, duas janelas de 20 min simulados representam pelo menos 40 s reais; pode levar mais devido à amostragem, ruído ou insuficiência de separação física. Sensor congelado requer 10 repetições consecutivas; não se diagnostica LDR congelado à noite sem excitação luminosa.

Agora o intervalo de amostragem é limitado também em tempo simulado. A configuração padrão (5 s reais, máximo nominal 300 s simulados entre amostras) preserva 5 s em ×60 e usa 1 s em ×300, evitando ultrapassar o limite de 900 s do motor de diagnóstico. O motor não descarta mais todas as janelas quando um atuador não relacionado muda de estado. As falhas continuam sendo diagnosticadas pelas medidas; não são gerados alertas artificiais a partir da flag de injeção.

## Testar regras e automação

Abra Regras, selecione uma regra e use Habilitar regra / Desabilitar regra. São alterações persistidas no Orion. `enabled` permite execução, `active` significa que a condição foi efetivamente atendida. Os exemplos iniciais são desabilitados de propósito. A lista é carregada automaticamente e os erros HTTP são exibidos. Para manutenção autônoma, habilite as autorizações desejadas na automação e selecione o modo Autônomo na aba Operação. Não habilite os dois sem supervisão durante a homologação.

## Testar Pick Up

1. Inicie na estufa principal. Escolha mesa 1, fileira 1, e use Manutenção · Pick Up. A missão navega, ajusta o braço e, se estiver vazio, abre a garra antes da política.
2. Observe a câmera original (Ao vivo). O cilindro escolhido deve estar visível; no vídeo ele aparece muito perto do limite inferior da imagem. A câmera, os mapas e os referenciais não foram alterados sem calibração física. Se necessário, teste também a estufa amigável (`bash tasks.sh up greenhouse-friendly`).
3. A interface agora mostra ação atual/limite, tentativa, contato da garra, elevação e motivo do fim. O Pick Up usa uma ação por inferência e até 120 ações adicionais em uma única continuação, sem teletransportar objetos ou reiniciar o mundo. Um contato com elevação confirmados continuam sendo exigidos; transporte ainda deve preservar o objeto. Comandos livres não recebem a abertura automática da garra.
4. Se falhar, envie o texto de diagnóstico e o arquivo mais recente `results/vla_*.jsonl`, além de `docker compose --profile integrated logs --tail=150 simulation rules gateway`. Isso distingue `action_limit`, `environment_limit`, erro de pose, perda de agarramento e falha de conexão. A imagem original é consultada apenas para diagnóstico; o Godot não alimenta a VLA.

Configurações opcionais no YAML existente (já presentes no ZIP completo; no patch os defaults abaixo são aplicados sem sobrescrever o YAML):

```yaml
groot:
  inference:
    # Existing fields remain unchanged
    pick_n_action_steps: 1
    pick_extra_actions: 120
missions:
  open_empty_gripper_before_pick: true
rules:
  sample_interval_max_sim_s: 300
```

Edite as seções existentes em vez de duplicá-las. `pick_extra_actions: 0` desabilita a continuação; `pick_n_action_steps: 2` restaura os chunks anteriores para pick. Depois da edição, `bash tasks.sh reload simulation rules gateway` recria os containers e reinicia a simulação, sem rebuild. Nenhuma alteração no checkpoint ou no controle físico original.

## Estado da validação

- 54 testes integrados e 18 testes baseline aprovados localmente (72 no total).
- Regressões específicas: primitivas do SAPIEN com acesso `scale` inválido, isolamento de malhas com erro, válvulas normais/defeituosas nos relógios ×60 e ×300, cabeçalhos e propagação de erros Orion via mocks, continuação do Pick Up e ausência de falso sucesso sem contato.
- Sintaxe Python e Bash verificadas; JSON e YAML analisados.
- Docker, Godot, SAPIEN, Orion e GR00T reais não puderam ser executados neste ambiente. A causa HTTP exata do 500 original não está demonstrada sem logs do Orion; foi corrigida uma incompatibilidade de cabeçalhos HTTP e adicionado diagnóstico. O ganho de taxa de sucesso do Pick Up ainda precisa ser medido, assim como a fidelidade final das texturas do GLB.
