# Instalação e diagnóstico

O comando padrão é `bash iniciar.sh`. Ele usa dependências do sistema e instala Docker/Compose e NVIDIA Container Toolkit caso necessários. Um driver NVIDIA funcional deve estar presente antes da execução (confirme com `nvidia-smi`). O instalador não modifica o driver. Em ambiente sem NVIDIA, use `bash iniciar.sh --infra`.

## Primeira inicialização

São usados cache Docker e Hugging Face, código oficial em `.local/Isaac-GR00T` e Godot local, se necessário. O script fixa a referência efetivamente usada no `.env`. O checkpoint é `nvidia/GR00T-N1.7-SimplerEnv-Fractal`; a revisão do modelo é resolvida no download. Para repetir esta instalação em outro host, preserve os identificadores de revisão registrados (sem divulgar credenciais). A coleta original não registrou os identificadores exatos. A opção padrão pode precisar de login Hugging Face para o [backbone](https://huggingface.co/nvidia/Cosmos-Reason2-2B); aceite termos da conta e use token de leitura. O token e arquivos locais não devem ser versionados.

| Problema | O que verificar |
| --- | --- |
| Erro de bind / porta em uso | `docker ps`, `ss -lntp`; altere as portas publicadas no `.env` ou pare a instância antiga. Não apague volumes para resolver uma porta. |
| Docker não inicia | `sudo systemctl status docker`; confirme Compose v2 e permissão do usuário. |
| GPU ou Vulkan | `nvidia-smi`, `bash tasks.sh doctor`; confirme driver e toolkit. |
| Modelo não pronto / falha HF | `bash tasks.sh logs groot`; termos aceitos, token, conectividade e espaço. Para nova credencial, atualize `HF_TOKEN` e rode o instalador novamente. |
| Sem interface | Verifique `GODOT_BIN` no `.env`, sessão desktop e versão do Godot. Rode `bash tasks.sh godot` depois de iniciar. |
| Cena não atualiza | `bash tasks.sh check-scene`, logs de simulation e gateway. |
| Falhas IoT / regras | `bash tasks.sh check-iot`, `bash tasks.sh check-rules` e logs. |

Os serviços de aplicação possuem novas portas publicadas em loopback para diminuir conflitos com as versões antigas. Veja `.env.example`. Para alterações de parâmetros, edite `config.yaml` e utilize os comandos de reload disponíveis em `bash tasks.sh help`.

## Política externa

Se for necessário reproduzir a instalação anterior com GR00T manual, configure em `config.yaml` a seção `groot.server` (por exemplo, `host.docker.internal`, porta 5555). Ajuste `GROOT_API_TOKEN` em `.env` de acordo com o servidor (se aplicável), e execute `bash iniciar.sh --groot-externo`. O endereço deve ser acessível ao container. O modo padrão gerenciado espera `groot:5555`.

## Comandos e fontes

`bash iniciar.sh --help` e `bash tasks.sh help` listam opções. Referências de instalação: [Isaac-GR00T oficial](https://github.com/NVIDIA/Isaac-GR00T), [checkpoint](https://huggingface.co/nvidia/GR00T-N1.7-SimplerEnv-Fractal), [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), [Docker](https://docs.docker.com/engine/install/ubuntu/), [Godot](https://godotengine.org/).

Para homologação: (1) iniciar `--infra` e testar IoT; (2) iniciar ambiente completo; (3) verificar cena, regras, carga do modelo e câmera; (4) realizar coleta manual; (5) habilitar regra de automação e injetar falha; (6) regenerar resultados e registrar versões/logs. Os testes no pacote não substituem essa homologação.
