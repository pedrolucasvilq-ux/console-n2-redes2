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

### Base preservada (T-BASE)
| ID | Requisito | Preparação | Passos | Esperado | Obtido | Versão | Situação |
|---|---|---|---|---|---|---|---|
| T-BASE-01 | RF-BASE-01 | login Admin | abrir *Serviços da base* | 5 serviços ativos com porta e boot; 4 configurações em vigor; fila do Postfix | 5 ativos (80, 143, 25, 22, 21 escutando, enabled); max_clients 0, 9 MiB, 10, MaxAuthTries 6; fila 0 | 3.4.0 | ✅ |
| T-BASE-02 | RF-BASE-04 | — | SSH → Testar conexão; Estado; Uso de disco | resposta de `consolessh` por chave | hostname/kernel/uptime (433 ms); 10 unidades active (663 ms); `df` com `/srv/arquivos` (441 ms) | 3.4.0 | ✅ |
| T-BASE-03 | RF-BASE-03 | — | OpenSSH → Parar; Testar conexão; Iniciar; Testar | parado → *Connection refused*; Iniciar religa sem SSH | v3.4.0: **Iniciar falhou** (`Missing privilege separation directory: /run/sshd`) → D-06. v3.4.1: inativo/22 fechada → refused → ativo/22 escutando (573 ms) | 3.4.0 → **3.4.1** | 🔁 |
| T-BASE-04 | RF-BASE-02 | — | MaxAuthTries = 3 → Aplicar | Concluída; em vigor = 3 | tarefa #49 concluída em 2889 ms; em vigor 3 | 3.4.1 | ✅ |
| T-BASE-05 | RF-BASE-02 | T-BASE-04 | Versões → restaurar valor anterior | nova versão; em vigor = 6 | versão #2 "restauração (versão #1, valor 6)"; em vigor 6 | 3.4.1 | ✅ |
| T-BASE-06 | RF-FTP-01 | arquivos na pasta FTP | Testar HTTP; FTP → Listar → baixar | HTTP 200; lista; download por FTP | HTTP 200 em `/` (14,6 ms) e `/arquivos/` (1,5 ms). v3.4.1: **lista falhou** (`501 Option not understood`) → D-07. v3.4.2: 5 arquivos; `dhcp_cliente.sh` baixado (3716 bytes) | 3.4.1 → **3.4.2** | 🔁 |
| T-BASE-07 | RF-MAIL-01 | e-mail enviado à caixa `pedro` com `sendmail` | Admin: caixa pedro → Consultar; Operador: lista de caixas | mensagens da caixa; o Operador só vê `suporte` | 2 mensagens (incluindo "Teste do console N2"); a caixa do Operador é `suporte` | 3.4.2 | ✅ |
| T-BASE-08 | RF-FTP-02 | — | upload pelo painel (Visão geral → FTP e arquivos) | hashes original = FTP = HTTP | `prova.txt` (3138 bytes): presente na listagem FTP; HTTP 200; os 3 SHA-256 iguais (`20fdc7bb…b6b9b1`); marcado como **Íntegro** | 3.4.4 | ✅ |

### DNS (T-DNS) — script `tests/ubuntu/dns_cliente.sh` no Ubuntu
| ID | Passos | Esperado | Obtido | Versão | Situação |
|---|---|---|---|---|---|
| T-DNS-01 | inicializar zonas; criar `demo` A; consultar do Ubuntu; ver auditoria | resposta com o IP e o serial da versão aplicada; evento de auditoria | resposta correta; seriais 2026120200 → 01 → 02 → 03 a cada versão; auditoria solicitada/concluída | 3.1.0 | ✅ |
| T-DNS-02 | nome inexistente; entrada inválida; remover alvo de CNAME; restaurar versão | NXDOMAIN; 400; recusa por dependência; versão válida recuperada com serial maior | NXDOMAIN; inválido recusado; remoção de `site` bloqueada pelo CNAME `www` (o teste passou a usar `demo`); restauração OK | 3.1.0 | ✅ |

### DHCP (T-DHCP) — script `tests/ubuntu/dhcp_cliente.sh`
| ID | Passos | Esperado | Obtido | Versão | Situação |
|---|---|---|---|---|---|
| T-DHCP-01 | Ubuntu em modo automático; `dhcp_cliente.sh` | endereço, /24, DNS .10, servidor .10 | .20/24, servidor DHCP .10, DNS .10, domínio empresa.test, concessão 600 s, sem gateway | 3.2.0 | ✅ |
| T-DHCP-02 | criar reserva MAC → .20; renovar; reserva duplicada; remover a reserva e renovar; restaurar | .20 observado; conflito recusado (409); sem reserva → pool (.100); restauração → .20 | .20 → (reserva removida, sem renovar) .20 → (renovação) .100 → (restaurada) .20; serviço seguiu operacional | 3.2.0 / 3.3.1 | ✅ |

### Laboratório virtual (T-VDI)
| ID | Passos | Esperado | Obtido | Versão | Situação |
|---|---|---|---|---|---|
| T-VDI-01 | Admin solicita P1 e P2; acessa por Remmina; executa tarefa no desktop | UUID/dono/senha próprios; desktop funcional | criação em 35–46 s; prontidão P1 31 s, P2 41,4 s; RDP OK; arquivo persistiu depois de desligar/iniciar (3.3.0–3.4.0). **Reexecução em 14/12 (v3.4.4):** `lab-admin-006`, tarefa #57 em 40,9 s, prontidão 36,2 s, IP .100 pela concessão; RDP pelo Remmina com terminal em `aluno@lab-admin-006` (hostname próprio); RAM livre do host 4855 → 3982 MiB | 3.3.0–3.4.4 | ✅ |
| T-VDI-02 | repetir solicitação; exceder cota; exceder capacidade | sem VM duplicada; recusa | segunda instância → "Cota excedida: no máximo 1 instância(s) por usuário", sem reserva nova (14/12); repetição pela mesma chave coberta pelo pytest | 3.3.0–3.4.4 | ✅ |
| T-VDI-03 | interromper o agente durante uma operação e retomar | reconciliação; parciais tratados; auditoria preservada | tarefa "desconhecido" → reconciliada depois de religar o agente | 3.3.0 | ✅ |
| T-VDI-04 | Operador pede P2; Operador tenta instância de outro; dono exclui | 403 "não autorizado"; exclusão preserva base e VMs do projeto | P2 recusado; exclusão OK. A VM já removida do host dava 403 → **D-04**, corrigido para 404 → exclusão concluída (3.4.0). 14/12: operador vê P2 "não autorizado" e "Instâncias (somente as suas): nenhuma"; exclusão pelo dono, tarefa #58 em 2,3 s. Os dados de acesso (com a senha) continuavam na tela depois da exclusão → **D-10**, corrigido na 3.4.5 | 3.4.0–3.4.5 | 🔁 |
| T-VDI-05 | medir consumo | RAM livre do host | sem instâncias 2078 MiB; P1 com sessão 799 MiB; P2 ociosa 1124 MiB | 3.4.0 | ✅ |

### Serviço exclusivo — Samba (T-EXT) — scripts `prova_samba.sh` e `experimento_smb.sh`
| ID | Passos | Esperado | Obtido | Versão | Situação |
|---|---|---|---|---|---|
| T-EXT-01 | P1 ana grava; P2 bruno lê; N1 bruno grava; N2 carla lista; N3 senha errada; Q1 ana 7 MiB (> soft); Q2 + 6 MiB (> hard 10) | P1, P2, Q1 permitidos; N1, N2, N3, Q2 negados | todos conforme; N1/N2 `ACCESS_DENIED`, N3 `LOGON_FAILURE`, Q2 `DISK_FULL`; integridade OK | 3.0.x | ✅ |
| T-EXT-02 | prova OK → console: Parar smbd → cliente tenta acessar → diagnóstico no painel (smbd inativo, 445 fechada, logs) → console: Iniciar → cliente acessa → prova completa | falha observada no cliente; recuperação pelo console; reteste conforme | prova 20:14 UTC OK → tarefa #51 parou → cliente `NT_STATUS_CONNECTION_REFUSED` → tarefa #53 iniciou (94 ms) → cliente lista `projetos` → prova 20:24 UTC OK | 3.4.2 | ✅ |
| T-EXT-03 | experimento N = 1, 2, 4, 8 × criptografia off/required | vazão e falhas registradas | 48 rodadas, 0 falhas; escrita satura em ~240 MiB/s a partir de N = 4; `required` com N = 8: 32 MiB/s (−87%) — ver [08](08-servico-exclusivo.md) | 3.0.x | ✅ |

### Transversais
| ID | Passos | Esperado | Obtido | Situação |
|---|---|---|---|---|
| T-SEG | Leitor (sem botões de ação na interface) envia `POST /api/base/servico` direto pelo console do navegador, com sessão e CSRF válidos; Operador tenta P2 | 403 + auditoria "recusada" sem segredo; serviço inalterado | Leitor: **403** "Ação não autorizada para o seu perfil." e auditoria `recusada` ("perfil Leitor sem operar"); menu sem Auditoria/Usuários; Operador P2 recusado; pytest ✅ (v3.4.4, 04/12) | ✅ |
| T-AUD | operações (Samba, recusa do Leitor), logout, login, consultar Auditoria | trilha consultável e ligada ao resultado pela correlação | depois do logout (18:53:36) e login (18:53:45), a recusa do Leitor (18:52:17) continua listada; filtro `samba`: cada `servico_start/stop` **solicitada** e o `samba.servico` **concluída** compartilham a correlação (por exemplo, `3b50c653b013`) | ✅ |
| T-DEP | clone completo da VM Debian (`Debian-reproducao`, rede `lab-repro`), console removido; `git clone` do repositório → `git checkout v3.4.5` → `deploy/setup.sh` → `/saude` → pytest no clone | dependências, migrações, serviços e saúde reproduzidos | setup 10/10; `console-web` e `console-worker` ativos; `/saude` versão 3.4.5, banco ok, worker_ok, coleta 2,1 s; smbd, named e kea ativos; pytest **84 passed** (no Debian o teste que depende de binários do sistema também roda) | ✅ |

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
