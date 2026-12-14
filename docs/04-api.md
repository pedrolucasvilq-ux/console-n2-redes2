# 04 — Contrato da API

Base: `https://<servidor>:8443`. As rotas `/api/*` recebem e devolvem JSON (UTF-8). As páginas HTML
usam as mesmas regras de sessão.

## 1. Regras comuns

| Aspecto | Regra |
|---|---|
| Autenticação | cookie de sessão `console_sessao` obtido em `POST /login`. A sessão fica no servidor (tabela `sessao`) e expira em 8 h (absoluta) ou 30 min sem atividade. O polling com o cabeçalho `X-Polling: 1` não renova a inatividade |
| CSRF | todo `POST` exige o cabeçalho `X-CSRF-Token` com o valor da meta `csrf` da página. Sem ele → 400 e auditoria `csrf_invalido` |
| Autorização | o decorador `exige(permissão, recurso)` roda em toda rota (matriz em [03](03-arquitetura.md#4-matriz-de-permissões)) |
| Correlação | o cabeçalho opcional `X-Correlacao` (até 32 caracteres) ou um gerado pelo servidor liga o pedido, a tarefa e a auditoria |
| Idempotência | operações que alteram algo recebem `chave` no corpo (16–64 caracteres `[A-Za-z0-9-]`, gerada no navegador com `crypto.randomUUID()`). Repetir a mesma chave devolve **a mesma tarefa**, sem executar de novo |
| Concorrência | uma tarefa aberta por recurso (índice único parcial). Uma segunda solicitação diferente no mesmo recurso → **409** com o id da tarefa aberta |
| Execução | rotas de alteração respondem **202 `{"tarefa": id}`**. O resultado vem por `GET /api/tarefas/<id>` |
| Limites | corpo até 10 MiB (`CONSOLE_UPLOAD_MAX_BYTES`); listas paginadas (`?pagina=`, `?q=`); logs truncados |

### Códigos de resposta

| Código | Quando | Corpo |
|---|---|---|
| 200 | consulta | dados |
| 202 | tarefa criada ou repetida | `{"tarefa": 42}` |
| 400 | validação falhou, chave inválida, CSRF ausente ou inválido | `{"erro": "mensagem para o usuário"}` |
| 401 | sessão ausente ou expirada | `{"erro": "Sessão expirada. Entre novamente.", "codigo": "sessao_expirada"}` |
| 403 | papel, escopo, perfil ou caixa não autorizados | `{"erro": "Ação não autorizada para o seu perfil."}` |
| 404 | recurso inexistente | `{"erro": ...}` |
| 409 | conflito: tarefa aberta, cota, capacidade, reserva duplicada, dependência DNS | `{"erro": ...}` |
| 401 (login) | credencial inválida ou login bloqueado por excesso de tentativas | página de login com mensagem genérica |
| 502 | serviço externo indisponível (FTP, IMAP) | `{"erro": "FTP indisponível: ..."}` |

As mensagens de erro não expõem traceback, caminho interno nem comando.

### Tarefa (`GET /api/tarefas/<id>`)
```json
{"id": 49, "tipo": "base.config", "recurso": "base-ssh", "situacao": "concluida",
 "resultado": {"servico": "ssh", "valor": 3}, "erro": null, "usuario": "admin",
 "criada": "2026-12-04T04:28:38-03:00", "duracao_ms": 2889, "correlacao": "a1b2c3d4e5f6"}
```
`situacao`: `solicitada` → `em_execucao` → `concluida` | `falha` | `desconhecido`. O campo `segredo`
nunca é devolvido.

### Timeout e repetição
| Situação | Comportamento |
|---|---|
| Script local passa do tempo (60 s padrão) | tarefa `desconhecido` e mensagem "a operação pode ter ocorrido". O worker reconcilia consultando o estado real e muda para `concluida` ou `falha`, com o sufixo `[reconciliada]` |
| Agente do laboratório passa do tempo (60 s; inventário 40 s) | igual. A criação é reconciliada pelo identificador `operacao` da instância |
| Navegador repete o POST (duplo clique, rede) | mesma `chave` → mesma tarefa |
| Usuário pede de novo depois de falhar | nova `chave` → nova tarefa |
| Polling do navegador | 1 s nas primeiras 20 consultas e 3 s depois; desiste em ~10 min e indica "consulte a página Tarefas" |

## 2. Rotas

### Sessão e painel
| Método | Rota | Permissão | Parâmetros | Resposta |
|---|---|---|---|---|
| GET/POST | `/login` | pública | form `username`, `password`, `csrf` | redireciona para `/` |
| POST | `/logout` | sessão | — | revoga a sessão |
| GET | `/saude` | pública | — | `{"aplicacao": "ok", "versao": "3.4.5", "banco": "ok", "worker_ultima_coleta_s": 3, "worker_ok": true}` |
| GET | `/api/metrics` | consultar | — | CPU, memória, disco, serviços, com `desatualizado` |
| GET | `/api/logs` | consultar | `unidade`, `q`, `pagina` | linhas do journal da unidade permitida |
| GET | `/api/tarefas`, `/api/tarefas/<id>` | consultar | — | o Operador e o Leitor veem só as próprias tarefas |

### Base (Apache, vsftpd, Postfix, Dovecot, SSH)
| Método | Rota | Permissão | Corpo | Observação |
|---|---|---|---|---|
| GET | `/api/base/estado` | consultar | — | estado, porta, boot, configs em vigor, versões, fila do Postfix |
| POST | `/api/base/servico` | operar | `unidade` ∈ {apache2, vsftpd, postfix, dovecot, ssh}, `acao` ∈ {start, stop, restart}, `chave` | valida a configuração antes de start/restart; confere o estado depois |
| POST | `/api/base/config` | configurar | `servico` ∈ {vsftpd, postfix, dovecot, ssh}, `valor` (inteiro na faixa), `chave` | faixas: vsftpd 1–50, postfix 1–50 MiB, dovecot 1–50, ssh 1–10 |
| POST | `/api/base/config/<vid>/restaurar` | configurar | `usar` = `anterior`, `chave` | cria uma nova versão |
| POST | `/api/base/ssh` | operar | `operacao` ∈ {identidade, estado, disco}, `chave` | SSH por chave para `consolessh` |
| GET | `/api/base/http` | consultar | — | status e tempo de `/` e `/arquivos/` |
| POST | `/api/ftp/upload` | enviar | multipart `file` | devolve os hashes original, FTP e HTTP |
| GET | `/api/ftp/lista` | consultar | — | NLST + SIZE + MDTM (até 500) |
| GET | `/api/ftp/baixar/<nome>` | consultar | nome sem caminho | arquivo pelo protocolo FTP |
| POST | `/api/email/send` | enviar | `sender`, `password`, `recipient`, `subject`, `body` | SMTP 25 |
| POST | `/api/email/caixa` | consultar | `caixa` (atribuída), `senha`, `pasta` | IMAP 143; a senha não é gravada |
| POST | `/api/ssh/hostname` | configurar | `hostname` | herdada da base; tarefa |

### DNS
| Método | Rota | Permissão | Corpo |
|---|---|---|---|
| GET | `/api/dns/estado`, `/api/dns/versoes/<n>`, `/api/dns/logs` | consultar | — |
| POST | `/api/dns/inicializar` | configurar | `chave` (cria os registros padrão: servidor, site, mail, console, MX) |
| POST | `/api/dns/registros` | configurar | `nome`, `tipo` ∈ {A, CNAME, MX, TXT}, `valor`, `ttl`, `prioridade` (MX), `ptr` (A), `substituir`, `chave` |
| POST | `/api/dns/registros/<chave_reg>/remover` | configurar | `chave`. **409** se outro registro depende dele |
| POST | `/api/dns/versoes/<n>/restaurar` | configurar | `chave` |
| POST | `/api/dns/servico` | operar | `acao`, `chave` |
| POST | `/api/dns/consultar` | consultar | `nome`, `tipo`, `tcp` (executa `dig` no servidor) |

### DHCP
| Método | Rota | Permissão | Corpo |
|---|---|---|---|
| GET | `/api/dhcp/estado`, `/api/dhcp/versoes/<n>`, `/api/dhcp/logs` | consultar | — |
| POST | `/api/dhcp/ativar` | configurar | `sem_outro_dhcp` (confirmação de que não há outro servidor DHCP no segmento), `chave`. **409** se já ativo |
| POST | `/api/dhcp/reservas` | configurar | `mac`, `ip`, `hostname`, `descricao`, `substituir`, `chave`. **409** em conflito de IP/MAC |
| POST | `/api/dhcp/reservas/<mac>/remover` | configurar | `chave` |
| POST | `/api/dhcp/versoes/<n>/restaurar` | configurar | `chave` |
| POST | `/api/dhcp/servico` | operar | `acao`, `chave` |

### Laboratório virtual
| Método | Rota | Permissão | Corpo | Observação |
|---|---|---|---|---|
| GET | `/api/lab/estado` | consultar | — | catálogo, perfis permitidos, cota, capacidade, host, instâncias do usuário (o Admin vê todas, sem credenciais alheias) |
| POST | `/api/lab/instancias` | tarefas_novos | `imagem`, `perfil`, `chave` | **403** perfil não autorizado; **409** cota ou capacidade |
| POST | `/api/lab/instancias/<id>/iniciar` · `/desligar` · `/excluir` | tarefas_novos | `chave` | só o dono; **404** se a instância não pertence ao usuário |
| POST | `/api/lab/instancias/<id>/acesso` | tarefas_novos | — | IP, porta 3389, usuário `aluno` e senha; só o dono; auditado |

### Samba (serviço exclusivo)
| Método | Rota | Permissão | Corpo |
|---|---|---|---|
| GET | `/api/samba/estado`, `/api/samba/versoes/<n>`, `/api/samba/logs` | consultar | — |
| POST | `/api/samba/compartilhamentos` | configurar | `nome`, `comentario`, `leitura[]`, `escrita[]` (usuários ou `@grupo`), `navegavel`, `criptografia` ∈ {off, desired, required}, `chave` |
| POST | `/api/samba/compartilhamentos/<nome>/remover` | configurar | `chave` |
| POST | `/api/samba/usuarios` | configurar | `nome`, `senha`, `grupos[]`, `cota_soft_mb`, `cota_hard_mb`, `chave` |
| POST | `/api/samba/usuarios/<nome>` · `/senha` · `/remover` | configurar | alteração, troca de senha, remoção |
| POST | `/api/samba/grupos` · `/grupos/<nome>/remover` | configurar | `nome`, `chave` |
| POST | `/api/samba/versoes/<n>/restaurar` | configurar | `chave` |
| POST | `/api/samba/servico` | operar | `acao`, `chave` |
| POST | `/api/samba/testar` | tarefas_novos | `usuario`, `senha`, `compartilhamento`, `chave` (lista e grava pelo `smbclient` no servidor) |

### Administração
| Método | Rota | Permissão | Corpo |
|---|---|---|---|
| GET | `/api/usuarios` | usuarios | — |
| POST | `/api/usuarios` | usuarios | `username`, `senha` (≥ 10, letras e números), `papel`, `escopo` |
| POST | `/api/usuarios/<id>` | usuarios | `papel`, `escopo`, `ativo`, `senha`, `revogar_sessoes` |
| GET | `/api/auditoria` | auditoria | `q`, `usuario`, `pagina` (o Operador recebe só as próprias ações) |

## 3. Agente do laboratório (host Windows)

Base: `http://192.168.56.1:8765`. Só aceita os IPs de origem configurados.

| Cabeçalho | Valor |
|---|---|
| `X-Lab-Tempo` | timestamp Unix; janela de ±60 s |
| `X-Lab-Assinatura` | `hex(HMAC-SHA256(chave, "MÉTODO\nCAMINHO\nTEMPO\n" + corpo))`; não pode repetir em 120 s |

| Método | Caminho | Corpo | Efeito |
|---|---|---|---|
| GET | `/inventario` | — | host (CPU, RAM livre, versão), VMs `lab-*` marcadas, consumo |
| POST | `/criar` | `operacao`, `nome`, `cpus`, `memoria_mb`, `imagem` | clone vinculado do snapshot, marca `lab/papel=instancia`, DMI com a identidade, inicia; idempotente por `operacao` |
| POST | `/iniciar` · `/desligar` · `/excluir` | `uuid` | só VMs marcadas como instância (403 caso contrário; 404 se não existir) |
| POST | `/limpar-dmi` | `uuid` | apaga a senha do DMI depois do primeiro boot |
| POST | `/operacao` | `operacao` | consulta o resultado de uma criação (reconciliação) |

Erros: 401 (assinatura, horário ou repetição), 403 (origem, ou VM não é instância), 404, 504 (timeout
do VBoxManage, "estado desconhecido").
