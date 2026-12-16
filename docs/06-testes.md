# 06 — Plano e resultados dos testes

**Ambientes:**
- **DEV:** container Linux; pytest com mocks; sem root.
- **LAB:** VMs reais da [02](02-infraestrutura.md). Servidor `servidor-debian`, cliente `servidor-teste` (Ubuntu), host Windows com VirtualBox 7.2.16.

As evidências ficam em [`evidencias/`](../evidencias/), com o mesmo ID do teste no nome do arquivo.
Cada uma indica a versão, o ambiente, a ação e o resultado.

## 1. Testes automatizados (DEV)

```bash
python3 -m pytest -q tests        # v3.4.5: 83 aprovados, 1 ignorado
```

| Arquivo | Cobre |
|---|---|
| `test_web.py` | login/logout e sessão revogada, senha errada e bloqueio, CSRF, matriz de permissões e escopo, recusa auditada, idempotência e concorrência de tarefas, senha não fica em claro, auditoria imutável, Operador vê só a própria auditoria, sessão expirada → 401 |
| `test_worker.py` | aplicação confirmada efetiva o estado, recusa mantém a versão anterior, timeout → desconhecido → reconciliação |
| `test_samba_config.py` | validação de nomes, permissões, cotas e geração do include |
| `test_dns_config.py` | validação de registros, dependências (CNAME), serial crescente, geração das zonas |
| `test_dhcp_config.py` | normalização de MAC, conflito de IP/MAC, pool, geração do JSON do Kea |
| `test_lab.py` | política de admissão (perfil por papel, cota, capacidade), reserva e dono pela API, provisionamento até disponível, falha no início limpa e libera a reserva, reconciliação de desligamento fora do console |
| `test_base.py` | faixas, caixas por usuário, Admin não lê caixa não atribuída, caminho FTP recusado, configuração confirmada pelo valor efetivo, SSH sem nova conexão restaura, listagem FTP sem MLSD |

O teste ignorado depende de binários do sistema que não existem no container.

## 2. Testes de aceitação (LAB)

Legenda: ✅ aprovado · ❌ reprovado (defeito aberto) · 🔁 reprovado e aprovado depois da correção · ⏳ pendente

Os caminhos de evidência são relativos à pasta [`evidencias/`](../evidencias/); cada subpasta tem um README com versão, ambiente, ação e resultado de cada arquivo.

### Resumo

| ID | Requisito | Situação | Evidência |
|---|---|---|---|
| [T-BASE-01](#t-base-01) | RF-BASE-01 | ✅ | `base/T-BASE-01a…c` |
| [T-BASE-02](#t-base-02) | RF-BASE-04 | ✅ | `base/T-BASE-02a…c` |
| [T-BASE-03](#t-base-03) | RF-BASE-03 | 🔁 | `base/T-BASE-03a…f` |
| [T-BASE-04](#t-base-04) | RF-BASE-02 | ✅ | `base/T-BASE-04a, 04b` |
| [T-BASE-05](#t-base-05) | RF-BASE-02 | ✅ | `base/T-BASE-05` |
| [T-BASE-06](#t-base-06) | RF-FTP-01 | 🔁 | `base/T-BASE-06a…c` |
| [T-BASE-07](#t-base-07) | RF-MAIL-01 | ✅ | `base/T-BASE-07a, 07b` |
| [T-BASE-08](#t-base-08) | RF-FTP-02 | ✅ | `base/T-BASE-08` |
| [T-DNS-01](#t-dns-01) | RF-DNS-01, RF-DNS-02 | ✅ | `dns/prova-dns-20261202-101716.txt`, `dns/prova-dns-20261202-102109.txt` |
| [T-DNS-02](#t-dns-02) | RF-DNS-02, RF-DNS-03 | ✅ | `dns/prova-dns-20261202-102109.txt` |
| [T-DHCP-01](#t-dhcp-01) | RF-DHCP-01, RF-DHCP-03 | ✅ | `dhcp/dhcp-antes*.txt`, `dhcp/dhcp-depois-20261202-104437.txt` |
| [T-DHCP-02](#t-dhcp-02) | RF-DHCP-02 | ✅ | `dhcp/prova-dhcp-20261202-104935.txt` |
| [T-VDI-01](#t-vdi-01) | RF-VDI-02, RF-VDI-03, RNF-DES-02 | ✅ | `lab/T-VDI-01a…d` (senha tarjada) |
| [T-VDI-02](#t-vdi-02) | RF-VDI-01, RF-TAR-01 | ✅ | `lab/T-VDI-02` |
| [T-VDI-03](#t-vdi-03) | RF-VDI-05 | ✅ | sem captura no repositório (sessão de 03/12); comportamento coberto por `test_lab.py` e `test_worker.py` |
| [T-VDI-04](#t-vdi-04) | RF-VDI-01, RF-VDI-04 | 🔁 | `lab/T-VDI-04a…f` |
| [T-VDI-05](#t-vdi-05) | RF-VDI-01 | ✅ | `lab/T-VDI-01a, 01b` |
| [T-EXT-01](#t-ext-01) | RF-EXT-01, RF-EXT-02, RF-EXT-03 | ✅ | `samba/prova-samba-20261202-091410.txt`, `samba/T-EXT-02a`, `samba/T-EXT-02f` |
| [T-EXT-02](#t-ext-02) | RF-EXT-05 | ✅ | `samba/T-EXT-02a…g` |
| [T-EXT-03](#t-ext-03) | RF-EXT-04 | ✅ | `samba/experimento-smb-20261202-092002.csv` |
| [T-SEG](#t-seg) | RF-ACE-01, RF-ACE-02 | ✅ | `seguranca/T-SEG-01`, `lab/T-VDI-04c` |
| [T-AUD](#t-aud) | RF-AUD-01 | ✅ | `seguranca/T-AUD-01, 02` |
| [T-DEP](#t-dep) | RNF-MAN-01 | ✅ | `deploy/T-DEP-01…04` |

### Base preservada

#### T-BASE-01
**Estado e ciclo de vida da base**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-BASE-01 |
| Preparação | v3.4.0 instalada; login Admin no navegador do Windows |
| Passos | abrir *Serviços da base* |
| Esperado | 5 serviços ativos com porta e boot; 4 configurações em vigor; fila do Postfix |
| Obtido | 5 ativos (80, 143, 25, 22, 21 escutando, enabled); max_clients 0, 9 MiB, 10, MaxAuthTries 6; fila 0 |
| Evidência | `base/T-BASE-01a…c` |
| Versão · data | 3.4.0 · 04/12 |
| Situação | ✅ |

#### T-BASE-02
**Operações SSH por chave**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-BASE-04 |
| Preparação | conta `consolessh` e `known_hosts` criados pelo setup (passo 8e); login Admin |
| Passos | SSH → Testar conexão; Estado dos serviços; Uso de disco |
| Esperado | respostas de `consolessh` autenticado por chave, com host conferido |
| Obtido | hostname/kernel/uptime (433 ms); 10 unidades active (663 ms); `df` com `/srv/arquivos` (441 ms) |
| Evidência | `base/T-BASE-02a…c` |
| Versão · data | 3.4.0 · 04/12 |
| Situação | ✅ |

#### T-BASE-03
**Recuperar o SSH sem usar SSH**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-BASE-03 |
| Preparação | SSH ativo; login Admin; contingência: console da VM no VirtualBox |
| Passos | OpenSSH → Parar; Testar conexão; Iniciar; Testar conexão |
| Esperado | parado → *Connection refused*; Iniciar religa o sshd sem SSH |
| Obtido | v3.4.0: **Iniciar falhou** (`Missing privilege separation directory: /run/sshd`) → defeito D-06. v3.4.1: inativo/22 fechada → refused → ativo/22 escutando (573 ms) |
| Evidência | `base/T-BASE-03a…f` |
| Versão · data | 3.4.0 → **3.4.1** · 04/12 |
| Situação | 🔁 |

#### T-BASE-04
**Configuração validada (MaxAuthTries)**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-BASE-02 |
| Preparação | MaxAuthTries em vigor = 6; login Admin |
| Passos | MaxAuthTries = 3 → Aplicar |
| Esperado | tarefa concluída; valor efetivo (`sshd -T`) = 3 |
| Obtido | tarefa #49 concluída em 2889 ms; em vigor 3 |
| Evidência | `base/T-BASE-04a, 04b` |
| Versão · data | 3.4.1 · 04/12 |
| Situação | ✅ |

#### T-BASE-05
**Restauração de versão**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-BASE-02 |
| Preparação | T-BASE-04 executado (versão #1) |
| Passos | Versões das configurações → restaurar valor anterior |
| Esperado | nova versão validada; em vigor = 6 |
| Obtido | tarefa #50; versão #2 "restauração (versão #1, valor 6)"; em vigor 6 |
| Evidência | `base/T-BASE-05` |
| Versão · data | 3.4.1 · 04/12 |
| Situação | ✅ |

#### T-BASE-06
**Teste HTTP e listagem/download FTP**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-FTP-01 |
| Preparação | arquivos na pasta do FTP; Apache e vsftpd ativos |
| Passos | Testar resposta HTTP; FTP → Listar → baixar |
| Esperado | HTTP 200; lista pelo FTP; download pelo protocolo FTP |
| Obtido | HTTP 200 em `/` (14,6 ms) e `/arquivos/` (1,5 ms). v3.4.1: **lista falhou** (`501 Option not understood`) → defeito D-07. v3.4.2: 5 arquivos; `dhcp_cliente.sh` baixado (3716 bytes) |
| Evidência | `base/T-BASE-06a…c` |
| Versão · data | 3.4.1 → **3.4.2** · 04/12 |
| Situação | 🔁 |

#### T-BASE-07
**Histórico IMAP por caixa atribuída**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-MAIL-01 |
| Preparação | e-mail enviado à caixa `pedro` com `sendmail`; `CONSOLE_CAIXAS=admin=pedro;operador=suporte` |
| Passos | Admin: caixa pedro → Consultar; Operador: abrir a seção |
| Esperado | mensagens da caixa; o Operador só tem `suporte` |
| Obtido | 2 mensagens (incluindo "Teste do console N2"); caixa do Operador: `suporte` |
| Evidência | `base/T-BASE-07a, 07b` |
| Versão · data | 3.4.2 · 04/12 |
| Situação | ✅ |

#### T-BASE-08
**Upload FTP com conferência de hash**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-FTP-02 |
| Preparação | `prova.txt` no Windows; vsftpd e Apache ativos; login Admin |
| Passos | Visão geral → FTP e arquivos → enviar |
| Esperado | SHA-256 original = baixado por FTP = baixado pelo site |
| Obtido | `prova.txt` (3138 bytes): presente na listagem; HTTP 200; os 3 SHA-256 iguais (`20fdc7bb…b6b9b1`); **Íntegro** |
| Evidência | `base/T-BASE-08` |
| Versão · data | 3.4.4 · 04/12 |
| Situação | ✅ |

### DNS — incremento 1

#### T-DNS-01
**Criar registro e consultar do cliente**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-DNS-01, RF-DNS-02 |
| Preparação | zonas inicializadas pelo console; Ubuntu usando o DNS 192.168.100.10; `dns_cliente.sh` copiado ao Ubuntu |
| Passos | consultas A/MX/PTR (UDP e TCP); criar `demo` A no console; consultar do Ubuntu; ver auditoria |
| Esperado | resposta com o IP e o serial da versão aplicada; evento de auditoria |
| Obtido | resposta correta; seriais 2026120200 → 01 → 02 → 03 a cada versão; auditoria solicitada/concluída. Na 1ª execução o resolvedor ainda não via `demo`; repetida com sucesso |
| Evidência | `dns/prova-dns-20261202-101716.txt`, `dns/prova-dns-20261202-102109.txt` |
| Versão · data | 3.1.0 · 02/12 |
| Situação | ✅ |

#### T-DNS-02
**Falhas e restauração no DNS**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-DNS-02, RF-DNS-03 |
| Preparação | T-DNS-01 |
| Passos | nome inexistente; entrada inválida; remover alvo de CNAME; remover `demo`; restaurar versão |
| Esperado | NXDOMAIN; 400; recusa por dependência; versão recuperada com serial maior |
| Obtido | NXDOMAIN; inválido recusado; remoção de `site` bloqueada pelo CNAME `www`; `demo` removido → NXDOMAIN → restaurado com serial 2026120203 |
| Evidência | `dns/prova-dns-20261202-102109.txt` |
| Versão · data | 3.1.0 · 02/12 |
| Situação | ✅ |

### DHCP — incremento 2

#### T-DHCP-01
**Migração do cliente para DHCP**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-DHCP-01, RF-DHCP-03 |
| Preparação | Kea ativado na `enp0s8`; reserva `08:00:27:2d:dd:fb → .20`; Ubuntu trocado para IPv4 automático |
| Passos | `dhcp_cliente.sh`; concessões no console |
| Esperado | endereço .20/24, DNS .10, servidor .10, sem gateway |
| Obtido | método auto; .20/24; servidor DHCP .10; DNS .10; domínio empresa.test; concessão 600 s; sem gateway |
| Evidência | `dhcp/dhcp-antes*.txt`, `dhcp/dhcp-depois-20261202-104437.txt` |
| Versão · data | 3.2.0 · 02/12 |
| Situação | ✅ |

#### T-DHCP-02
**Reserva, renovação e restauração**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-DHCP-02 |
| Preparação | T-DHCP-01 |
| Passos | reserva duplicada; remover a reserva; renovar; restaurar a reserva; renovar |
| Esperado | conflito recusado (409); sem reserva → pool; com reserva → .20 |
| Obtido | duplicada recusada; .20 → (removida, sem renovar) .20 → (renovação) .100 → (restaurada) .20; serviço seguiu operacional |
| Evidência | `dhcp/prova-dhcp-20261202-104935.txt` |
| Versão · data | 3.2.0 / 3.3.1 · 02/12 |
| Situação | ✅ |

### Laboratório virtual — incremento 3

#### T-VDI-01
**Criar, acessar e usar um desktop**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-VDI-02, RF-VDI-03, RNF-DES-02 |
| Preparação | agente no Windows; snapshot `v1` da base; DHCP ativo; Ubuntu com Remmina; login Admin |
| Passos | solicitar P1; acompanhar; Acessar; conectar pelo Remmina; abrir um programa |
| Esperado | identidade, senha e IP próprios; pronto em < 60 s; desktop funcional |
| Obtido | 03/12: criação 35–46 s, prontidão P1 31 s e P2 41,4 s, arquivo persistiu ao desligar/iniciar. 14/12: `lab-admin-006`, tarefa #57 em 40,9 s, prontidão 36,2 s, IP .100; terminal `aluno@lab-admin-006`; RAM livre do host 4855 → 3982 MiB |
| Evidência | `lab/T-VDI-01a…d` (senha tarjada) |
| Versão · data | 3.3.0–3.4.4 · 03 e 14/12 |
| Situação | ✅ |

#### T-VDI-02
**Cota e repetição**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-VDI-01, RF-TAR-01 |
| Preparação | T-VDI-01 com a instância do Admin ativa |
| Passos | solicitar uma segunda P1 |
| Esperado | recusa sem criar nem reservar |
| Obtido | "Cota excedida: no máximo 1 instância(s) por usuário"; capacidade inalterada. Repetição pela mesma chave: coberta pelo pytest |
| Evidência | `lab/T-VDI-02` |
| Versão · data | 3.4.4 · 14/12 |
| Situação | ✅ |

#### T-VDI-03
**Falha do agente e reconciliação**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-VDI-05 |
| Preparação | criação em andamento |
| Passos | interromper o agente; religar |
| Esperado | tarefa "desconhecido" reconciliada; parciais tratados; auditoria preservada |
| Obtido | tarefa "desconhecido" → reconciliada depois de religar o agente |
| Evidência | sem captura no repositório (sessão de 03/12); comportamento coberto por `test_lab.py` e `test_worker.py` |
| Versão · data | 3.3.0 · 03/12 |
| Situação | ✅ |

#### T-VDI-04
**Perfis por papel, isolamento e exclusão**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-VDI-01, RF-VDI-04 |
| Preparação | login Operador em janela anônima; instância do Admin existente |
| Passos | Operador: ver perfis e instâncias; Admin: Acessar → Excluir; `VBoxManage list vms` |
| Esperado | P2 não autorizado; instância alheia invisível; exclusão remove só a instância |
| Obtido | P2 "não autorizado"; "Instâncias (somente as suas): nenhuma"; exclusão #58 em 2,3 s; restaram Debian, Ubuntu e base. Defeitos: VM já removida → 403 (**D-04**, corrigido para 404); quadro de acesso visível depois da exclusão (**D-10**, corrigido; reteste #60) |
| Evidência | `lab/T-VDI-04a…f` |
| Versão · data | 3.4.0–3.4.5 · 04 e 14/12 |
| Situação | 🔁 |

#### T-VDI-05
**Consumo real das instâncias**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-VDI-01 |
| Preparação | sem instâncias; depois P1 e P2 |
| Passos | ler a RAM livre do host no console |
| Esperado | queda da RAM livre compatível com o perfil |
| Obtido | sem instâncias 2078 MiB; P1 com sessão 799 MiB; P2 ociosa 1124 MiB (03/12); 4855 → 3982 MiB com P1 (14/12) |
| Evidência | `lab/T-VDI-01a, 01b` |
| Versão · data | 3.3.0–3.4.4 |
| Situação | ✅ |

### Serviço exclusivo Samba — incremento 4

#### T-EXT-01
**Acesso permitido/negado e cotas**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-EXT-01, RF-EXT-02, RF-EXT-03 |
| Preparação | grupo `smb-projetos`; usuários `ana` (cota 5/10 MiB), `bruno`, `carla`; compartilhamento `projetos` (leitura bruno, escrita @smb-projetos); `prova_samba.sh` no Ubuntu |
| Passos | P1 ana grava; P2 bruno lê; N1 bruno grava; N2 carla lista; N3 senha errada; Q1 ana 7 MiB; Q2 + 6 MiB |
| Esperado | P1, P2, Q1 permitidos; N1, N2, N3, Q2 negados |
| Obtido | todos conforme; N1/N2 `ACCESS_DENIED`, N3 `LOGON_FAILURE`, Q2 `DISK_FULL`; integridade OK |
| Evidência | `samba/prova-samba-20261202-091410.txt`, `samba/T-EXT-02a`, `samba/T-EXT-02f` |
| Versão · data | 3.0.x · 02/12; 3.4.2 · 04/12 |
| Situação | ✅ |

#### T-EXT-02
**Falha controlada e recuperação**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-EXT-05 |
| Preparação | T-EXT-01 conforme |
| Passos | console: Parar smbd → cliente tenta acessar → diagnóstico (estado, porta, logs) → console: Iniciar → cliente acessa → prova completa |
| Esperado | falha observada no cliente; recuperação pelo console; reteste conforme |
| Obtido | tarefa #51 parou → `NT_STATUS_CONNECTION_REFUSED` → tarefa #53 iniciou (94 ms) → cliente lista `projetos` → prova 20:24 UTC conforme |
| Evidência | `samba/T-EXT-02a…g` |
| Versão · data | 3.4.2 · 04/12 |
| Situação | ✅ |

#### T-EXT-03
**Leitura/escrita concorrente**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-EXT-04 |
| Preparação | compartilhamentos `carga` (off) e `cargacripto` (required); usuário `carga`; `experimento_smb.sh` |
| Passos | N = 1, 2, 4, 8 sessões × criptografia off/required × escrita/leitura × 3 repetições |
| Esperado | vazão agregada e falhas registradas |
| Obtido | 48 rodadas, 0 falhas; escrita satura em ~240 MiB/s a partir de N = 4; required com N = 8: 32 MiB/s (−87%). Análise em [08](08-servico-exclusivo.md) |
| Evidência | `samba/experimento-smb-20261202-092002.csv` |
| Versão · data | 3.0.x · 02/12 |
| Situação | ✅ |

### Transversais: segurança, auditoria, implantação

#### T-SEG
**Autorização no backend**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-ACE-01, RF-ACE-02 |
| Preparação | Leitor logado (sem botões de ação na interface); DevTools do navegador |
| Passos | Leitor envia `POST /api/base/servico` (parar apache2) com a própria sessão e CSRF; Operador pede P2 |
| Esperado | 403 + auditoria "recusada" sem segredo; serviço inalterado |
| Obtido | **403** "Ação não autorizada para o seu perfil."; auditoria `recusada` ("perfil Leitor sem operar"); Apache ativo; menu do Leitor sem Auditoria/Usuários; Operador P2 recusado; pytest ✅ |
| Evidência | `seguranca/T-SEG-01`, `lab/T-VDI-04c` |
| Versão · data | 3.4.4 · 04/12 |
| Situação | ✅ |

#### T-AUD
**Auditoria persistente e correlacionada**

| Campo | Conteúdo |
|---|---|
| Requisito | RF-AUD-01 |
| Preparação | eventos de T-SEG e T-EXT-02 registrados |
| Passos | Admin: logout → login → Auditoria; filtro recurso = samba |
| Esperado | trilha consultável depois de sair e entrar; pedido e resultado ligados pela correlação |
| Obtido | recusa do Leitor (18:52:17) listada depois do logout (18:53:36) e login (18:53:45); `servico_stop` *solicitada* e `samba.servico` *concluída* com a mesma correlação (`3b50c653b013`) |
| Evidência | `seguranca/T-AUD-01, 02` |
| Versão · data | 3.4.4 · 04/12 |
| Situação | ✅ |

#### T-DEP
**Reprodução a partir do repositório**

| Campo | Conteúdo |
|---|---|
| Requisito | RNF-MAN-01 |
| Preparação | clone completo da VM Debian (`Debian-reproducao`, rede `lab-repro`), console removido; VM original desligada |
| Passos | `git clone` → `git checkout v3.4.5` → `deploy/setup.sh` → `/saude` → `systemctl is-active` → pytest num venv novo |
| Esperado | instalação, migrações, serviços e saúde reproduzidos |
| Obtido | setup 10/10; console-web e console-worker ativos; `/saude` 3.4.5, banco ok, worker_ok, coleta 2,1 s; smbd, named e kea ativos; pytest **84 passed** |
| Evidência | `deploy/T-DEP-01…04` |
| Versão · data | 3.4.5 · 14/12 |
| Situação | ✅ |

## 3. Defeitos encontrados

| ID | Encontrado em | Sintoma | Causa | Correção | Versão |
|---|---|---|---|---|---|
| D-01 | implantação v3.0.0 | worker falhava ao gravar | `console.db` com 0644; o worker (`consolexec`) não podia escrever | setup aplica 0660 em `console.db*` | 3.0.1 |
| D-02 | uso do Samba | alerta "divergente" aparecia sem motivo | uma única coleta transitória já disparava o alerta | alerta só depois de 2 coletas seguidas | 3.0.1 |
| D-03 | reinstalação | Kea perdeu a configuração ativa | setup sobrescrevia `kea-dhcp4.conf` | só instala a inicial se ainda não for do console; restaurado do backup | 3.3.1 |
| D-04 | T-VDI-04 | excluir instância já removida do host → 403 | o agente checava a marca antes de checar se a VM existia | 404 "não encontrada no host" e o console conclui | 3.4.0 (agente) |
| D-05 | T-VDI-01 | login RDP/SSH falhava com a senha gerada | caracteres ambíguos (l/1, O/0) digitados errado | alfabeto sem ambíguos | 3.4.0 (agente) |
| D-06 | T-BASE-03 | "Iniciar" SSH falhava com o sshd parado | systemd remove `/run/sshd` ao parar; `sshd -t` exige o diretório | `preparar_sshd()` recria antes de validar | 3.4.1 |
| D-07 | T-BASE-06 | listar FTP → `501 Option not understood` | `ftplib.mlsd` envia `OPTS MLST`, que o vsftpd não implementa | NLST + SIZE + MDTM; teste automatizado | 3.4.2 |
| D-09 | T-SEG (04/12) | página da base como Leitor: todos os serviços "desconhecido", coleta de 32 s, DESATUALIZADO | com o agente do Windows inacessível, a coleta do laboratório esperava até 40 s por tentativa no mesmo laço das outras coletas | coleta do laboratório com timeout de 6 s e espera crescente (30 s → 300 s) enquanto o agente falhar; teste automatizado (3.4.3). A falha passou a ser registrada no journal do worker, porque antes ia só para o banco (3.4.4). Diagnóstico: `curl` do Debian para o agente desligado ficou 38 s sem resposta (pacotes descartados pelo Windows). O mesmo atraso aparece na auditoria das tarefas do Samba antes da correção: 32–37 s entre *solicitada* e *concluída*, com execução de ~95 ms. As tarefas também esperavam o laço preso | 3.4.3–3.4.4 |
| D-10 | T-VDI-04 (14/12) | depois de excluir a instância, o quadro "Dados de acesso" com a senha continuava visível | a página não limpava o quadro quando a instância deixava de estar disponível | `lab.js` guarda qual instância está com o acesso aberto e limpa o quadro quando ela é excluída, desligada ou recebe uma ação; reteste: tarefa #60, quadro some | 3.4.5 |
| D-08 | T-DNS-01 | o script de teste removia `seusite.com` do `/etc/hosts` do Ubuntu | `sed` apagava a linha inteira do IP | linha restaurada manualmente (`echo "192.168.100.10 seusite.com" \| sudo tee -a /etc/hosts`) | script de teste |

## 4. Pendências

Nenhuma pendência de teste em 14/12/2026: todos os testes de aceitação estão aprovados e com evidência.
As limitações conhecidas, que não são defeitos abertos, estão no [README](../README.md#limitações-e-pendências).
