# Estufa Digital — Final 1.3

Correções e calibração experimental após os testes de 13/12/2026.

## Atualizar a instalação Final 1.2

Feche o Godot e encerre qualquer missão. Na **pasta atual** do projeto:

```bash
unzip -o ~/Downloads/Estufa_Digital_Patch_Final_1_3.zip -d .
bash tasks.sh up greenhouse
bash tasks.sh godot
```

O caminho do ZIP pressupõe que ele foi salvo em Downloads. Faça backup dos arquivos de código se tiver alterações locais. O patch não contém `.env`, `config.yaml`, mapas, resultados nem volumes. Ele preserva o endereço GR00T e o caminho do Godot. O `up` reconstrói as camadas alteradas, reaproveita a imagem base do ManiSkill, reinicia a cena e remove falhas virtuais anteriores. Não execute `delete --yes`. O servidor GR00T permanece externo. Para instalar do zero, use o ZIP completo e siga o README.

## 1. Pick Up: distância e referência histórica

Nos ZIPs ManiSkill V1.1/V1.2, a mesa 1 fileira 1 tinha a base em (-4.15,-1.10) e o cilindro em (-4.11,-1.82), em metros. Distância horizontal nominal: 0,721 m. Desde a V1.4, a posição é (-4.27,-1.10) e o cilindro fica em (-4.27,-1.92): 0,82 m. A conversa de homologação indica que a V1.1 conseguiu coletar após um segundo comando; não há uma taxa de sucesso registrada por versão. A mudança de distância é uma hipótese testável, não uma causa comprovada.

Na Final 1.3, a base avança 0,10 m na estufa principal (distância nominal 0,72 m) e 0,05 m na amigável (0,67 m para a fileira ilustrada). Todos os 24 pontos de cada mapa usam a direção do yaw, inclusive as mesas do lado oposto. Colisores, trajetória diferencial, câmera de cabeça, posição dos objetos, controlador e critério de sucesso permanecem. Não há clipping ou substituição das ações da VLA. A aproximação física e a visibilidade do alvo precisam ser testadas.

Os defaults acima também valem para a configuração antiga. Para ajustar, **adicione** a chave abaixo dentro da seção `robot.navigation` já existente, sem substituir a seção inteira:

```yaml
    work_forward_offset_m:
      greenhouse: 0.10
      greenhouse-friendly: 0.05
```

0.0 restaura o afastamento da Final 1.2; valores positivos aproximam, negativos afastam. Limites de configuração: -0,20 a +0,15 m. Se houver contato na navegação ou se o alvo sair do quadro, interrompa e reduza o offset (por exemplo para 0,05 ou 0,00). Não desabilite `stop_on_contact` para forçar a aproximação. O código não valida o alcance nem a folga do robô sem a física real.

Após editar o YAML, na estufa principal use `bash tasks.sh reload simulation` (reinicia o mundo; sem rebuild). Se estiver em outro mundo, use `bash tasks.sh up greenhouse-friendly` ou `bash tasks.sh up reference` para selecionar explicitamente o mundo.

### Teste comparativo

- Com automação desabilitada, comece com a garra vazia. Execute Manutenção · Pick Up na mesa 1/fileira 1. Observe o frame original, não somente o Godot.
- Compare 0,00 / 0,05 / 0,10 m, reinicializando o mundo entre tentativas, com a mesma instrução `Pick up the orange cylinder`. Sugestão: 5 tentativas por distância inicialmente.
- Repita na mesa 4/fileira 1, para conferir orientação oposta. Se necessário, compare com o mundo `reference` usando `Executar VLA` e a instrução oficial `Pick up the coke can`.
- O sucesso exige agarramento e elevação reais; a assistência de transporte só atua após detecção física do agarramento.
- Os arquivos `results/vla_*.jsonl` agora incluem `tcp_world_m`, `object_world_m`, `tcp_object_distance_m` e `base_pose` por ação de Pick Up. Se o braço descer demais, envie o arquivo e a imagem original; não altere arbitrariamente os referenciais do controlador.

## 2. Câmera da garra experimental

O contrato do checkpoint oficial GR00T N1.7 SimplerEnv-Fractal para `simpler_env_google` tem somente `video.image`, com um instante temporal. Não se deve acrescentar uma modalidade desconhecida ou confundir duas câmeras com dois instantes de uma câmera. Para duas entradas reais, o servidor precisa anunciar ambas e utilizar um checkpoint/configuração compatível com as duas vistas. Um contrato aceito também não prova que o modelo foi treinado nessa configuração.

O padrão continua `single` (câmera original sem nenhuma alteração). Para habilitar a câmera experimental sem alterar o input do modelo atual, adicione **dentro da seção `groot` existente**:

```yaml
  cameras:
    mode: diagnostic
    wrist_key: wrist_image
    width: 320
    height: 256
    fovy_deg: 65
    eye_tcp_m: [-0.12, 0.0, 0.07]
    look_at_tcp_m: [0.06, 0.0, 0.0]
```

Reinicie a simulação. Durante uma tarefa VLA, a câmera montada no TCP é capturada e salva no arquivo `results/wrist_<run_id>.jpg`, atualizado de forma limitada. No Godot, use **Ver câmera da garra (teste)**; **Capturar último frame** retorna à câmera original. A pose da câmera da garra é experimental e configurável no frame do TCP; não foi calibrada fisicamente.

Para enviar as duas imagens ao modelo, configure `mode: dual` e `wrist_key` igual à modalidade anunciada pelo servidor compatível. O cliente consulta o contrato antes de inferir. Se o servidor anunciar apenas `image`, a missão falha explicitamente, sem enviar ações incompatíveis da VLA; não há fallback silencioso para uma única imagem. O robô pode ter navegado até o alvo antes da validação da política.

```bash
bash tasks.sh check-cameras
```

Execute com o robô ocioso e servidor GR00T ativo. A consulta não reinicia a política, não movimenta o robô e não executa inferência. `Server video modalities: ["image"]` é o resultado esperado do checkpoint atual. O modo dual é suporte experimental de transporte de duas imagens, não um novo checkpoint treinado. A captura extra também pode aumentar latência e VRAM. Para preservar o desempenho em uso normal, use `single`.

## 3. Manutenção autônoma

Na Final 1.2, selecionar Autônomo não era suficiente: as autorizações iniciais eram `auto_inspection=false`, `auto_pick=false` e apenas `effect: pick`. Logo, uma perda de pacote não tinha uma ação associada, mesmo quando o modo estava autônomo. Além disso, atualizações periódicas da missão podiam sobrescrever a seleção do dropdown antes do clique em Aplicar modo.

Na aba Regras, em **AUTOMAÇÃO POR ANOMALIA**, há três novos botões:

- **Autorizar Pick Up em qualquer alerta:** salva permissões e associa `effect`, `packet_loss`, `frozen` e `noise` a `pick`, depois solicita modo autônomo.
- **Autorizar inspeção em qualquer alerta:** associa os quatro tipos a `inspect`.
- **Desativar automação:** salva permissões desabilitadas e solicita modo manual.

Esses presets substituem o mapa de automação existente somente quando acionados explicitamente. O editor JSON permanece disponível para regras específicas. Por padrão nada é habilitado automaticamente; autorizações já persistidas no Orion são mantidas. Um preset pode despachar uma missão para um alerta já aberto. Use com supervisão, garra vazia e robô ocioso. A troca de modo pode ser rejeitada quando uma missão estiver em execução; desabilitar futuras automações não aborta uma missão atual, use Abortar.

Teste inicialmente a inspeção (independe do sucesso da VLA), depois o Pick Up. Em Regras, clique no preset desejado, aguarde o ACK e até um ciclo de releitura do Orion (10 s por padrão). Verifique:

```bash
bash tasks.sh check-rules
```

A saída agora inclui `Robot automation status` e deve mostrar modo `autonomous`, estado ocioso e robô online, além das permissões persistidas. Para criar um alerta localizável no setor D:

```bash
bash tasks.sh fault solo004 packet_loss on 1
```

Aguarde o alerta (~20 s desde a última amostra, conforme configuração) e observe a missão. A regra de perda de pacotes deve levar o robô à mesa 4/fileira 1. Se usar DHT, a anomalia é global e utiliza o alvo global configurado. Ao terminar, remova a falha:

```bash
bash tasks.sh fault solo004 packet_loss off
```

Se não iniciar, examine:

```bash
bash tasks.sh logs rules
```

Os logs registram o motivo por alerta, por exemplo `manual_mode`, `no_automatic_action_for_...`, `auto_pick_disabled`, `waiting_for_robot_idle`, `automation_authorization_unavailable`, `dispatched_pick` e o ACK terminal. Uma tentativa que foi iniciada e falhou não é repetida indefinidamente. Até três tentativas de admissão são permitidas somente em caso de rejeição explícita por robô ocupado/não pronto, com intervalo `command_retry_s`; um ACK ausente não causa reenvio automático. Um Pick Up não resolve automaticamente a anomalia ambiental. Se o robô já estiver segurando um objeto, outra coleta continua proibida.

## 4. Validação e limites

- 59 testes integrados aprovados e 18 testes baseline aprovados (77 no total). Inclui 48 poses de aproximação, contrato RGB simples/duplo, roteamento do alerta até o gerenciador de missões e retry limitado por rejeição de admissão.
- Sintaxe Python e Bash verificada. Godot, Docker, SAPIEN, MQTT, Orion e GR00T reais não foram executados neste ambiente. Os novos testes não comprovam colisões, visibilidade, retenção, melhora de taxa de agarramento ou funcionamento físico da câmera da garra.
- A exportação 3D que passou com zero avisos, a detecção de perda de pacote e as correções Orion da versão anterior não foram substituídas. A principal mudança adicional na automação é a autorização explícita e a rastreabilidade.
- Referência do contrato do checkpoint: https://huggingface.co/nvidia/GR00T-N1.7-SimplerEnv-Fractal/blob/main/experiment_cfg/conf.yaml
