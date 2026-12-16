# 05 — Implementação e configuração

## 1. Organização do repositório

```
README.md                 porta de entrada
app/                      aplicação Flask (web) e worker
  __init__.py             create_app, configuração por ambiente, registro dos blueprints, VERSAO
  db.py                   conexão SQLite (WAL), transação IMMEDIATE, migrações
  migracoes/NNN_*.sql     esquema versionado (PRAGMA user_version)
  seguranca.py            sessão no servidor, CSRF, limite de login, PERMISSOES, exige(), cabeçalhos (CSP)
  auditoria.py            registrar() + sanitizar(); somente inserção
  tarefas.py              fila idempotente (criar, como_dict)
  worker.py               loop do executor: pegar → executar → finalizar → reconciliar; coletores
  coletas.py              coletas periódicas com intervalo por recurso e marca de desatualizado
  remoto.py               chamada "sudo -n /usr/local/sbin/console-<x>" com timeout
  segredos.py             cifra/decifra Fernet com a chave de /etc/console-n2
  cli.py                  python -m app.cli migrar | listar | usuario <nome> <papel>
  rotas/                  auth (login, logout, /saude), painel (métricas, logs, FTP, e-mail, hostname), admin
  base/                   serviços da base: web.py (rotas), config.py (faixas, caixas), execucao.py (handlers)
  samba/ dns/ dhcp/       cada um: config.py (validação e geração, funções puras), web.py, execucao.py
  lab/                    config.py (catálogo, perfis, cotas, admissão), agente.py (cliente HMAC), web.py, execucao.py
  sistema/                handler do hostname e coleta de métricas (sem privilégio)
  modules/                adaptadores herdados da base (métricas, FTP, e-mail), revisados
  templates/ static/      Jinja2, Bootstrap, JS por página (sem script inline)
agente/                   agente do host Windows: agente_lab.py, agente.json.example, instalar-agente.ps1
infra/
  sbin/                   executores root: console-samba, -dns, -dhcp, -base, -sistema; console-ssh-op (comando forçado)
  sudoers/console-n2      regra do consolexec
  systemd/                console-web.service, console-worker.service
  bind/ kea/              configurações iniciais (instaladas só na primeira vez)
  lab/preparar-base.sh    receita da imagem-base do laboratório
config/console.env.example parâmetros com valores fictícios
deploy/setup.sh           instalação/atualização idempotente
tests/                    pytest (unidade e integração com mocks) e tests/ubuntu (cliente real)
docs/ evidencias/         documentação e evidências
```

A separação **config.py (puro) × execucao.py (efeitos) × web.py (HTTP)** se repete em todos os módulos.
Por isso validação e geração de configuração são testadas sem root e sem serviços reais.

## 2. Bibliotecas

| Biblioteca | Uso | Versão |
|---|---|---|
| Flask | web, sessões, templates | ≥ 3.0, < 4 |
| Gunicorn | servidor WSGI com TLS | ≥ 22, < 24 |
| cryptography | Fernet (segredos em trânsito e senha das instâncias) | ≥ 42 |
| psutil | métricas do sistema | ≥ 5.9 |
| stdlib | `sqlite3`, `ftplib`, `imaplib`, `smtplib`, `subprocess`, `hmac`, `urllib` | Python 3 do Debian 13 |
| Bootstrap 5, Chart.js | interface (arquivos locais em `app/static`) | — |
| pytest | testes (só no ambiente de desenvolvimento) | — |

As versões exatas instaladas na VM `Debian 1` (v3.4.5) estão versionadas em [`requirements.lock`](../requirements.lock) e são estas:

| Pacote | Versão |
|---|---|
| Flask | 3.1.3 |
| Werkzeug | 3.1.9 |
| Jinja2 | 3.1.6 |
| gunicorn | 23.0.0 |
| cryptography | 51.0.0 |
| psutil | 7.2.2 |
| blinker, click, itsdangerous, MarkupSafe, packaging, cffi, pycparser | 1.9.0, 8.5.1, 2.2.0, 3.0.4, 26.4, 2.1.1, 3.12 |

O setup grava de novo `/opt/console-n2/requirements.lock` com `pip freeze` em cada instalação. Para instalar exatamente essas versões: `pip install -r requirements.lock`.

## 3. Contas técnicas, diretórios e permissões

| Conta | Tipo | Grupo | Para quê | Privilégio |
|---|---|---|---|---|
| `console` | sistema, sem shell | `console` | processo web (Gunicorn) | nenhum sudo |
| `consolexec` | sistema, sem shell | `console`, `systemd-journal` | worker | `sudo -n` só para os 5 scripts `console-*` |
| `consolessh` | sistema, senha bloqueada | — | destino SSH das operações predefinidas | `authorized_keys` com `restrict,command="/usr/local/sbin/console-ssh-op",from="192.168.100.10,127.0.0.1"` |
| `ftpuser` | usuário da base | — | backend FTP do console | dono da pasta `arquivos` |
| `ana`, `bruno`, `carla`, `carga` | usuários Samba de teste | `smb-usuarios`, `smb-projetos` | provas e experimento | conforme compartilhamento |

| Caminho | Dono / modo | Conteúdo |
|---|---|---|
| `/opt/console-n2` | root, 0755 | código, `venv`, `requirements.lock` |
| `/etc/console-n2` | root:console, 0750 | `console.env`, `segredos.key`, `lab-agente.key` (0640), `tls/` |
| `/var/lib/console-n2` | console:console, 2770 | `console.db*` (0660), `ssh/` (0700 consolexec: chave, known_hosts) |
| `/usr/local/sbin/console-*` | root, 0755 | executores privilegiados |
| `/etc/sudoers.d/console-n2` | root, 0440 | regra do worker (validada com `visudo -cf`) |
| `/var/lib/samba-console/arquivos.img` → `/srv/arquivos` | root:smb-usuarios, 0750 | disco loop ext4 de 2 GiB com `usrquota,grpquota,nodev,nosuid,noexec` |
| `/etc/samba/console-shares.conf` | root, 0644 | compartilhamentos gerados (incluído no `smb.conf`) |
| `/etc/bind/zonas/` | root:bind | `db.empresa.test`, `db.192.168.100` gerados |
| `/etc/kea/kea-dhcp4.conf` | root:_kea, 0640 | configuração gerada |
| `/etc/ssh/sshd_config.d/99-console.conf`, `/etc/dovecot/conf.d/99-console.conf` | root, 0644 | drop-ins da configuração básica |

## 4. Unidades de serviço

| Unidade | Execução | Endurecimento |
|---|---|---|
| `console-web.service` | `gunicorn --workers 2 --threads 4 --timeout 60 --bind 0.0.0.0:8443 --certfile … wsgi:app`, usuário `console` | `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, `ReadWritePaths=/var/lib/console-n2` |
| `console-worker.service` | `python -m app.worker`, usuário `consolexec`, `Restart=always` | `PrivateTmp` (precisa de sudo, por isso sem `NoNewPrivileges`) |

## 5. Parâmetros (`/etc/console-n2/console.env`)

Modelo em `config/console.env.example` (valores fictícios). O setup gera os segredos. Os outros valores
são ajustados por ambiente:

| Variável | Exemplo | Como preencher |
|---|---|---|
| `CONSOLE_SECRET_KEY` | gerada | não editar; trocar invalida as sessões |
| `CONSOLE_DB` | `/var/lib/console-n2/console.db` | — |
| `CONSOLE_CHAVE_SEGREDOS` | `/etc/console-n2/segredos.key` | — |
| `CONSOLE_SERVIDOR_IP` | `192.168.100.10` | IP do servidor na rede interna |
| `CONSOLE_SESSAO_ABSOLUTA_S` / `_INATIVIDADE_S` | `28800` / `1800` | duração da sessão |
| `CONSOLE_LOGIN_MAX_FALHAS` / `_JANELA_S` | `5` / `900` | limite de tentativas |
| `FTP_HOST`, `FTP_USUARIO`, `FTP_SENHA`, `FTP_PASTA` | `ftpuser`, pasta `arquivos` | a senha é pedida no setup |
| `HTTP_ARQUIVOS`, `SMTP_HOST` | `http://192.168.100.10/arquivos` | — |
| `CONSOLE_CAIXAS` | `admin=pedro;operador=suporte` | caixas IMAP que cada usuário do console pode ler |
| `LAB_AGENTE_URL`, `LAB_AGENTE_CHAVE` | `http://192.168.56.1:8765`, `…/lab-agente.key` | IP do host na rede host-only |
| `CONSOLE_UPLOAD_MAX_BYTES` | `10485760` (opcional) | limite de upload |

## 6. Executores privilegiados

Cada script recebe um **subcomando** e argumentos validados. Não existe "executar comando arbitrário".

| Script | Subcomandos | Validação antes de aplicar |
|---|---|---|
| `console-samba` | coletar, instalado, aplicar (include gerado), usuario-criar/alterar/senha/remover/info, grupo-criar/remover, servico | `testparm`; nomes por expressão regular (compartilhamento `^[a-z][a-z0-9_-]{1,30}$`, usuário `^[a-z][a-z0-9_-]{2,30}$`, grupo `^smb-[a-z0-9-]{2,28}$`); cotas inteiras |
| `console-dns` | coletar, instalado, aplicar (zonas), servico | `named-checkzone` nas duas zonas; `named-checkconf` |
| `console-dhcp` | coletar, instalado, aplicar, servico | `kea-dhcp4 -t` como usuário do Kea |
| `console-base` | coletar, servico `<unidade> <start\|stop\|restart>`, config `<servico> <valor>`, restaurar | ferramenta nativa (`sshd -t`, `postfix check`, `doveconf -n`, `apache2ctl configtest`), estabilidade (ativo + porta escutando 4 vezes seguidas), valor efetivo conferido |
| `console-sistema` | hostname `<nome>` | hostname RFC 1123 |
| `console-ssh-op` | identidade, estado, disco | comando forçado: ignora qualquer outra entrada |

## 7. Agente do host (Windows)

| Item | Valor |
|---|---|
| Código | `agente/agente_lab.py`: um único arquivo, só biblioteca padrão do Python (`http.server`, `hmac`, `subprocess`) |
| Instalação | `agente/instalar-agente.ps1`, rodado pelo **usuário comum** do Windows. Cria `C:\lab-agente`, copia o agente, cria `agente.json` a partir do exemplo e restringe `lab-agente.key` ao usuário atual (`icacls`) |
| Firewall | regra criada **uma vez** por um administrador (o instalador mostra o comando): entrada TCP 8765, local 192.168.56.1, remoto só 192.168.56.10 |
| Execução | `Start-Process pyw -ArgumentList '-3','C:\lab-agente\agente_lab.py' -WindowStyle Hidden`, sem janela e **sem** privilégio de administrador. Parar: `Get-Process pythonw \| Stop-Process` |
| Log | `C:\lab-agente\agente.log` (origem, rota, resultado; nunca a senha) |
| Operações | `GET /inventario`, `POST /criar`, `/iniciar`, `/desligar`, `/excluir`, `/limpar-dmi`, `/operacao` (contrato em [04 §3](04-api.md#3-agente-do-laboratório-host-windows)) |
| Proteções | origem permitida; HMAC-SHA256 com janela de ±60 s e anti-replay; corpo ≤ 64 KiB; só toca VMs `lab-*` com a marca `lab/papel=instancia`; nunca liga nem altera a imagem-base |

### `agente.json` (exemplo sem segredos: `agente/agente.json.example`)

| Campo | Exemplo | Como preencher |
|---|---|---|
| `escutar` | `192.168.56.1` | IP do Windows na rede host-only (`ipconfig`, adaptador VirtualBox Host-Only) |
| `porta` | `8765` | igual a `LAB_AGENTE_URL` no `console.env` |
| `origens_permitidas` | `["192.168.56.10"]` | IP host-only do Debian |
| `arquivo_chave` | `lab-agente.key` | cópia de `/etc/console-n2/lab-agente.key` (gerada pelo setup; nunca vai para o Git) |
| `vboxmanage` | `C:\\Program Files\\Oracle\\VirtualBox\\VBoxManage.exe` | caminho da instalação do VirtualBox |
| `imagem_base`, `snapshot` | `BASE-LAB-DEBIAN`, `v1` | nome da VM base e do snapshot (iguais ao catálogo em `app/lab/config.py`) |
| `rede_interna` | `lab` | rede interna do VirtualBox onde o Kea entrega IP |
| `perfis` | P1 1/1024, P2 2/2048 | iguais a `PERFIS` do console |

## 8. Laboratório virtual

### Catálogo e imagem
| Campo | Valor |
|---|---|
| id | `debian13-xfce-xrdp`, versão 1 |
| VM base / snapshot | `BASE-LAB-DEBIAN` / `v1` |
| SHA-256 do disco | `D03043C3…F653146B6` (em `app/lab/config.py`) |
| Conteúdo | Debian 13, Xfce, xrdp (3389), usuário `aluno` |
| Persistência | `/home/aluno` fica no disco da instância até a exclusão |

### Perfis, cotas e capacidade
| Item | Valor | Onde |
|---|---|---|
| P1 | 1 vCPU, 1024 MiB — desktop leve | `PERFIS` |
| P2 | 2 vCPU, 2048 MiB — ferramentas pesadas | `PERFIS` |
| Perfis por papel | Admin: P1 e P2 · Operador: P1 · Leitor: nenhum | `PERFIS_POR_PAPEL` |
| Cota por usuário | 1 instância, 2048 MiB | `COTA_POR_USUARIO` |
| Capacidade do host | 3072 MiB e 3 vCPU (sobra depois do Windows, Debian e Ubuntu) | `CAPACIDADE` |
| Reservam recursos | solicitada, em_criacao, iniciando, disponivel, em_exclusao | `RESERVAM` (desligada libera CPU/RAM) |
| Prontidão | IP da concessão Kea do MAC + TCP 3389; limite de 300 s | `PRONTIDAO_TIMEOUT_S` |

### Estados da instância
```mermaid
stateDiagram-v2
  [*] --> solicitada
  solicitada --> em_criacao: worker pega a tarefa
  em_criacao --> iniciando: clone + DMI + start
  iniciando --> disponivel: IP + 3389 OK
  em_criacao --> falha: erro no agente (recursos parciais limpos)
  iniciando --> falha: prontidão excedida
  disponivel --> desligada: desligar
  desligada --> iniciando: iniciar
  disponivel --> em_exclusao: excluir
  desligada --> em_exclusao: excluir
  falha --> em_exclusao: excluir
  em_exclusao --> excluida
  excluida --> [*]
```

### Identidade dos clones
- **Nome e hostname:** `lab-<dono>-NNN`. MAC gerado pelo VirtualBox. UUID próprio.
- **DMI serial:** `lab:<nome>:<senha em base64>`. A unidade `lab-primeiro-boot` (da imagem-base) lê o valor e aplica hostname, senha do `aluno`, novas chaves SSH do host e um novo certificado xrdp. Depois da prontidão, o console chama `/limpar-dmi`.
- **Senha:** 16 caracteres em 4 grupos, alfabeto sem ambíguos (`abcdefghjkmnpqrstuvwxyz23456789`), guardada cifrada (Fernet) e mostrada só ao dono.

### Política de dados e recuperação de tarefas
- Desligar preserva o disco. Excluir remove a VM e o disco (`unregistervm --delete`) e mantém a linha `excluida` e os eventos (`lab_evento`) como histórico.
- Recuperação:
  - criação com timeout → reconciliação pela `operacao` (consulta `/operacao` e o inventário);
  - clone encontrado sem credencial registrada → removido;
  - VM que sumiu do host → a exclusão é concluída (404 do agente);
  - falha na limpeza → registrada para ação manual.

## 9. Como preparar a aplicação (resumo; detalhes em [07](07-implantacao-operacao.md))

| Onde | Usuário | Comando |
|---|---|---|
| Debian | `pedro` (sudo) | `git clone … && cd console-n2 && sudo bash deploy/setup.sh` |
| Windows | usuário comum | `scp pedro@192.168.56.10:lab-agente.key .\Downloads\` e `powershell -ExecutionPolicy Bypass -File instalar-agente.ps1` |
| Windows | administrador (uma vez) | regra de firewall da porta 8765 (mostrada pelo instalador) |
| Debian | `pedro` | `rm ~/lab-agente.key` |
| Windows | usuário comum | `Start-Process pyw -ArgumentList '-3','C:\lab-agente\agente_lab.py' -WindowStyle Hidden` |
| Navegador | admin do console | DNS → Inicializar; DHCP → Ativar; Samba → grupos, usuários e compartilhamentos |
