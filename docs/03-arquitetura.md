# 03 — Arquitetura, dados e segurança

## 1. Componentes

```mermaid
flowchart LR
  subgraph FE["Frontend (navegador)"]
    HTML["Jinja2 + Bootstrap<br/>JS sem inline (CSP)"]
  end
  subgraph BE["console-web — conta console, sem sudo"]
    AUTH[auth / seguranca<br/>sessão, CSRF, papéis]
    MOD[blueprints: painel, admin, base,<br/>samba, dns, dhcp, lab]
    TQ[tarefas.criar<br/>fila idempotente]
    AUD[auditoria.registrar]
  end
  subgraph PERS["Persistência"]
    DB[(SQLite WAL<br/>/var/lib/console-n2/console.db)]
  end
  subgraph EX["console-worker — conta consolexec"]
    LOOP[loop: pegar → executar → finalizar → reconciliar]
    COL[coletores periódicos]
    HND[handlers samba/dns/dhcp/base/lab]
  end
  subgraph PRIV["root via sudo -n restrito"]
    SC["/usr/local/sbin/console-samba · console-dns · console-dhcp<br/>console-base · console-sistema"]
  end
  HTML -- HTTPS/JSON --> AUTH --> MOD --> TQ --> DB
  MOD --> AUD --> DB
  LOOP --> DB
  HND -- subprocess --> SC
  HND -- "SSH (chave, known_hosts fixo)" --> OP["consolessh → console-ssh-op"]
  HND -- "HTTP + HMAC" --> AGT["agente Windows → VBoxManage"]
  COL --> SC
```

### Fluxo de uma operação

```mermaid
sequenceDiagram
  participant N as Navegador
  participant W as console-web
  participant D as SQLite
  participant K as console-worker
  participant S as script root / agente
  N->>W: POST /api/... {dados, chave}
  W->>W: sessão, CSRF, papel/escopo, validação
  W->>D: INSERT tarefa (solicitada) + auditoria "solicitada"
  W-->>N: 202 {tarefa: id}
  loop polling 1 s → 3 s
    N->>W: GET /api/tarefas/id
  end
  K->>D: UPDATE solicitada → em_execucao (atômico)
  K->>S: executar (timeout)
  alt confirmado
    S-->>K: OK + verificação
    K->>D: concluida + estado de domínio + auditoria
  else erro conhecido
    K->>D: falha (motivo) — configuração anterior mantida/restaurada
  else timeout
    K->>D: desconhecido → reconciliar consultando o estado real
  end
  W-->>N: situação final
```

## 2. Implantação e fronteiras de confiança

```mermaid
flowchart TB
  subgraph Z1["Zona 1 — não confiável"]
    NAV[Navegador do usuário]
  end
  subgraph Z2["Zona 2 — Debian, processos sem privilégio"]
    WEB["console-web (console)<br/>/opt/console-n2"]
    WRK["console-worker (consolexec)"]
    DB[(console.db 0660 console:console)]
    ETC["/etc/console-n2 (root:console 0640)<br/>console.env · segredos.key · lab-agente.key · tls/"]
  end
  subgraph Z3["Zona 3 — root"]
    SCR[console-* scripts<br/>validam todos os argumentos]
    SRV[serviços do sistema]
  end
  subgraph Z4["Zona 4 — host Windows"]
    AG[agente_lab.py<br/>usuário comum] --> VB[VirtualBox]
  end
  NAV == "fronteira A: TLS + sessão + CSRF + papel" ==> WEB
  WRK == "fronteira B: sudoers (5 caminhos fixos)" ==> SCR --> SRV
  WRK == "fronteira C: origem + HMAC + timestamp + anti-replay, só host-only" ==> AG
  WEB --- DB --- WRK
  WEB -. lê .- ETC
  WRK -. lê .- ETC
```

| Fronteira | Controle |
|---|---|
| A — navegador → web | HTTPS; cookie `HttpOnly`, `Secure`, `SameSite=Strict`; sessão no servidor (absoluta 8 h, inatividade 30 min); token CSRF no cabeçalho `X-CSRF-Token`; autorização no backend em toda rota; CSP sem inline; erros sem detalhes internos |
| B — worker → root | `sudo -n` só para 5 scripts; `env_reset`; `secure_path`; argumentos validados nos scripts (nomes, faixas, IPs, MACs); nada de shell interpretando entrada |
| C — worker → agente | lista de IPs de origem permitidos; HMAC-SHA256 sobre método, caminho, timestamp e corpo; janela de ±60 s; assinatura já vista nos últimos 120 s é recusada (anti-replay); corpo limitado a 64 KiB; o agente só mexe em VMs com nome `lab-` **e** marca `lab/papel=instancia` |
| D — worker → SSH | conta `consolessh` com `restrict,command=...,from=...`; `known_hosts` fixado e `StrictHostKeyChecking=yes` |

## 3. Modelo de dados

```mermaid
erDiagram
  usuario ||--o{ sessao : abre
  usuario ||--o{ tarefa : solicita
  tarefa ||--o| samba_versao : aplica
  tarefa ||--o| dns_versao : aplica
  tarefa ||--o| dhcp_versao : aplica
  tarefa ||--o| base_config_versao : aplica
  lab_instancia ||--o{ lab_evento : registra
  samba_usuario }o--o{ samba_grupo : "grupos (JSON)"
  samba_compartilhamento }o--o{ samba_usuario : "leitura/escrita (JSON)"
  usuario {
    int id PK
    text username UK
    text senha_hash
    text papel
    text escopo
    int ativo
  }
  sessao {
    text id PK
    int usuario_id FK
    real criada
    real ultimo
    int revogada
  }
  tarefa {
    int id PK
    text chave UK
    text tipo
    text recurso
    text situacao
    blob segredo
    text correlacao
  }
  auditoria {
    int id PK
    text instante
    text usuario
    text recurso
    text acao
    text resultado
    text correlacao
    text detalhes
  }
  coleta {
    text recurso PK
    text dados
    real coletado_em
    text erro
  }
  lab_instancia {
    int id PK
    text nome UK
    text dono
    text perfil
    text uuid
    text mac
    text ip
    blob senha
    text estado
  }
```

### Migrações (`app/migracoes`, controle por `PRAGMA user_version`)
| Nº | Arquivo | Conteúdo |
|---|---|---|
| 1 | `001_inicial.sql` | usuario, sessao, login_tentativa, tarefa (+ índice único parcial `ux_tarefa_aberta`), auditoria (+ gatilhos), coleta, tabelas Samba |
| 2 | `002_dns.sql` | dns_registro, dns_versao |
| 3 | `003_dhcp.sql` | dhcp_reserva, dhcp_versao |
| 4 | `004_lab.sql` | lab_instancia, lab_evento |
| 5 | `005_base.sql` | base_config_versao |

As migrações só **acrescentam** tabelas e índices. Por isso, um código anterior continua funcionando
com um banco mais novo: as tabelas extras são ignoradas. Isso é o que permite a reversão de versão (ver
[07](07-implantacao-operacao.md#reversão)).

### Três tipos de dado, três lugares

| Tipo | Onde fica | Fonte da verdade |
|---|---|---|
| Dados da aplicação (usuários, sessões, tarefas, auditoria, versões, instâncias) | `console.db` | o banco |
| Configuração dos servidores (smb.conf incluído, zonas, `kea-dhcp4.conf`, drop-ins) | arquivos em `/etc` | **o arquivo aplicado**. O banco guarda as versões e a "atual"; o coletor compara e sinaliza divergência |
| Concessões DHCP | `/var/lib/kea/kea-leases4.csv` (do Kea) | o Kea. O console só lê, não copia para o banco |
| Coletas (estado, métricas) | tabela `coleta` (uma linha por recurso, sobrescrita) | o serviço; marcada como desatualizada depois de 3 intervalos |

### Retenção
| Dado | Política atual |
|---|---|
| auditoria | indefinida; somente inserção (gatilhos `auditoria_sem_update` e `auditoria_sem_delete`) |
| tarefas | indefinida; o `segredo` cifrado é apagado ao terminar a tarefa |
| sessões / tentativas de login | revogadas por flag; **sem expurgo automático** (limitação) |
| versões de configuração | indefinida (são poucas e pequenas) |
| instâncias do laboratório | a linha fica como `excluida` (histórico); a VM e o disco são removidos |
| arquivos Samba de usuário removido | mantidos em `/srv/arquivos` (retenção deliberada) |

## 4. Matriz de permissões

| Permissão (`app/seguranca.py`) | Admin | Operador | Leitor | Exemplos de rota |
|---|:-:|:-:|:-:|---|
| `consultar` | ✅ | ✅ | ✅ | estado, métricas, logs, versões, lista/download FTP, teste HTTP |
| `operar` (com escopo) | ✅ | ✅ | ❌ | `/api/*/servico`, `/api/base/ssh` |
| `enviar` (com escopo) | ✅ | ✅ | ❌ | upload FTP, envio de e-mail |
| `configurar` | ✅ | ❌ | ❌ | registros DNS, reservas DHCP, Samba, config da base, restaurações |
| `usuarios` | ✅ | ❌ | ❌ | `/usuarios`, `/api/usuarios` |
| `auditoria` | ✅ global | ✅ só as próprias | ❌ | `/auditoria` |
| `tarefas_novos` (com escopo) | ✅ | ✅ | ❌ | laboratório, teste de acesso Samba |
| Perfis do laboratório | P1, P2 | P1 | — | `PERFIS_POR_PAPEL` |
| Caixas IMAP | só as atribuídas (`CONSOLE_CAIXAS`) | só as atribuídas | — | o Admin **não** lê qualquer caixa |
| Instâncias | só as próprias | só as próprias | — | credencial e ações só para o dono |

Toda recusa devolve 403 com a mensagem genérica "Ação não autorizada para o seu perfil." e grava
auditoria `recusada` com o motivo (`perfil X sem Y`).

## 5. Auditoria

- **O que é gravado:**
  - login com sucesso, falha e bloqueio, logout, sessão expirada e CSRF inválido;
  - cada solicitação ("solicitada"), recusa ("recusada") e resultado do worker ("concluida", "falha", "desconhecido");
  - cada reconciliação (`*_reconciliacao`);
  - leitura de caixa IMAP e download FTP.
- **Campos:** instante, usuário, papel, recurso, ação, resultado, **correlação** (a mesma no pedido, na tarefa e no resultado), IP e detalhes em JSON.
- **Sanitização:** `auditoria.sanitizar` remove campos cujo nome contenha `senha`, `password`, `token`, `segredo`, `secret`, `csrf` ou `corpo` antes de gravar.
- **Imutabilidade:** os gatilhos `BEFORE UPDATE` e `BEFORE DELETE` abortam com erro. O painel não tem rota de alteração.

## 6. Segredos

| Segredo | Onde | Quem lê | Como é gerado |
|---|---|---|---|
| `CONSOLE_SECRET_KEY` (assina o cookie) | `/etc/console-n2/console.env` 0640 root:console | web, worker | setup (`secrets.token_urlsafe(48)`) |
| Chave Fernet | `/etc/console-n2/segredos.key` 0640 | web cifra, worker decifra | setup |
| Senha do `ftpuser` | `console.env` | web | digitada no setup |
| Chave HMAC do agente | `/etc/console-n2/lab-agente.key` 0640 e `C:\lab-agente\agente.json` | worker, agente | setup (`token_hex(32)`) |
| Chave TLS | `/etc/console-n2/tls/console.key` 0640 | web | setup (autoassinado, 825 dias) |
| Chave SSH do executor | `/var/lib/console-n2/ssh/id_ed25519` 0600 consolexec | worker | setup |
| Senhas de usuários Samba (em trânsito) | coluna `tarefa.segredo` cifrada | worker | apagada ao fim da tarefa |
| Senha do desktop de cada instância | `lab_instancia.senha` cifrada (Fernet) | dono, pelo painel | gerada pelo agente (16 caracteres sem ambíguos) |
| Senhas dos usuários do console | `usuario.senha_hash` (hash werkzeug) | — | definidas no setup ou pelo Admin |

A chave Fernet fica **separada** do banco, como pede a seção 7.1. Nada disso está no Git: o `.gitignore`
bloqueia `*.env`, `*.key`, `*.pem`, `*.db` e `agente.json`.

## 7. Recuperação

| Situação | Mecanismo |
|---|---|
| Configuração inválida | o script valida com a ferramenta nativa antes de aplicar (`testparm`, `named-checkzone`, `kea-dhcp4 -t`, `sshd -t`, `postfix check`, `doveconf -n`). Se recusar, o arquivo anterior volta |
| Serviço não sobe depois do reload | o arquivo anterior é restaurado e há novo reload; a tarefa fica "falha" com a etapa |
| Valor efetivo diferente do pedido | (base) restauração e falha "etapa=verificacao" |
| Timeout ou executor sem resposta | tarefa "desconhecido": o recurso fica bloqueado até a reconciliação consultar o estado real |
| Worker reiniciado no meio de uma tarefa | no início, tarefas `em_execucao` são reconciliadas |
| Falha na criação de instância | `_limpar` remove apenas a VM marcada e registra o que não conseguiu remover |
| SSH parado | "Iniciar" pelo worker local, sem SSH (v3.4.1); contingência: console da VM |
| Configuração antiga desejada | restaurar uma versão gera uma nova versão validada |
| Banco | backup online pela API de backup do SQLite (ver [07](07-implantacao-operacao.md#5-backup)) |
