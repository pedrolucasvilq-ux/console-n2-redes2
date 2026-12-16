# 01 — Visão, requisitos e rastreabilidade

## 1. Visão

### Problema
Uma empresa, aqui representada pelo laboratório do IFCE Campus Acopiara, mantém serviços de arquivos,
correio e acesso remoto que dependem de comandos manuais. O conhecimento fica concentrado em poucas
pessoas, não há registro de quem alterou o quê, e uma configuração errada derruba o serviço sem caminho
claro de volta.

### Público-alvo
| Perfil | Quem é | O que precisa |
|---|---|---|
| Admin | responsável pela infraestrutura | configurar serviços, gerir usuários do console, ver toda a auditoria |
| Operador | suporte técnico | operar o ciclo de vida dos serviços e usar o laboratório (perfil leve) sem alterar configurações |
| Leitor | monitoramento, coordenação | consultar estado, métricas e logs, sem alterar nada |

### Objetivos
1. Operar os serviços pelo navegador, sem shell de root, com autorização por papel e escopo.
2. Toda alteração passa por validação, vira uma versão restaurável e deixa auditoria.
3. Acrescentar DNS, DHCP, laboratório virtual e um serviço exclusivo à base já existente, sem quebrá-la.
4. Medir e comprovar o comportamento de cada serviço em um cliente real (VM Ubuntu).

### Escopo
**Dentro:** o servidor Debian `servidor-debian` e os serviços listados no README; o cliente Ubuntu
`servidor-teste` como cliente de prova; o host Windows com VirtualBox, para o laboratório.

**Fora:** publicação do console na Internet, alta disponibilidade, múltiplos servidores administrados (o
modelo prevê escopo por servidor, mas só `debian` existe), certificado emitido por uma CA.

### Restrições
- Hardware: um único host (Ryzen 5 5500, 15,9 GiB de RAM). O laboratório tem teto de 3 GiB e 3 vCPU.
- Rede interna isolada (`lab`, 192.168.100.0/24), sem gateway para a Internet. A internet do Debian vem
  pela interface NAT.
- O web não roda como root nem tem sudo (seção 7.1 do enunciado).
- Nenhum segredo no Git, no frontend ou nos logs.

### Funcionalidades existentes (base N1/N2 parte 1) e o que mudou
| Funcionalidade da base | Situação no v3 |
|---|---|
| Login com três papéis | **preservada e reforçada**: sessão no servidor, CSRF, limite de tentativas, senhas definidas na instalação (as senhas fixas da v2 foram removidas) |
| Métricas e estado dos serviços | **preservada** e ampliada para 8 serviços, com indicação de dado desatualizado |
| Upload FTP + publicação no site | **preservada**: upload, listagem e download pelo backend, conferência por hash |
| Envio de e-mail / IMAP | **preservada**: envio SMTP e histórico IMAP restrito às caixas atribuídas |
| Troca de hostname por SSH | **substituída** por operações SSH predefinidas, só de leitura, com chave, comando forçado e identidade do host fixada; a v2 usava chave sem verificar o host |
| Ciclo de vida e configuração dos serviços da base | **acrescentado** (v3.4.0) |

### Incrementos finais
DNS (v3.1.0), DHCP (v3.2.0), laboratório virtual (v3.3.0) e serviço exclusivo Samba (v3.0.0; o
experimento e as provas são descritos em [08](08-servico-exclusivo.md)).

---

## 2. Requisitos funcionais

Prioridade: **M** = obrigatório pelo enunciado, **D** = desejável.
Situação: ✅ atendido e comprovado · 🟡 atendido, evidência pendente · ⬜ não atendido.

| ID | Requisito | Prior. | Critério de aceitação | Situação |
|---|---|---|---|---|
| RF-ACE-01 | Autenticar usuários com papel e escopo | M | login válido abre sessão; inválido mostra mensagem genérica; após 5 falhas em 15 min, bloqueio temporário | ✅ |
| RF-ACE-02 | Autorizar cada ação no backend | M | rota proibida devolve 403 e grava auditoria "recusada" | ✅ |
| RF-ACE-03 | Gerir usuários do console (Admin) | M | criar, desativar e trocar papel; operação auditada | ✅ |
| RF-PAI-01 | Visão geral com métricas e estado em tempo real | M | atualiza por polling; coleta velha marcada como "desatualizado" | ✅ |
| RF-BASE-01 | Ciclo de vida de Apache, vsftpd, Postfix, Dovecot e SSH | M | iniciar/parar/reiniciar com verificação posterior do estado e da porta | ✅ |
| RF-BASE-02 | Configuração básica validada por serviço | M | valor fora da faixa recusado; validação nativa antes do reload; valor efetivo conferido; versão restaurável | ✅ |
| RF-BASE-03 | Recuperar o SSH sem depender do SSH | M | "Iniciar" funciona com o sshd parado | ✅ (v3.4.1) |
| RF-BASE-04 | Operações SSH predefinidas por chave | M | identidade do host fixada; conta com comando forçado; só leitura | ✅ |
| RF-FTP-01 | Upload, listagem e download pelo backend FTP | M | navegador fala só HTTPS; nome com caminho recusado | ✅ (v3.4.2) |
| RF-FTP-02 | Integração com o site e comparação de hash | M | arquivo enviado aparece em `/arquivos/` com o mesmo SHA-256 | ✅ |
| RF-MAIL-01 | Enviar e-mail de teste e consultar histórico IMAP | M | só as caixas atribuídas ao usuário; senha IMAP não é gravada | ✅ |
| RF-DNS-01 | Criar/remover registros A, CNAME, MX, TXT (+PTR) | M | `named-checkzone` antes de aplicar; serial cresce; consulta do Ubuntu responde a versão aplicada | ✅ |
| RF-DNS-02 | Versões e restauração das zonas | M | restaurar gera nova versão com serial maior | ✅ |
| RF-DNS-03 | Recusar entrada inválida e remoção com dependência | M | nome inválido → 400; remover alvo de CNAME → recusado | ✅ |
| RF-DHCP-01 | Ativar o escopo só na interface interna | M | `kea-dhcp4 -t` antes; escuta só `enp0s8` | ✅ |
| RF-DHCP-02 | Reservas por MAC com detecção de conflito | M | IP ou MAC repetido recusado; reserva observada no cliente | ✅ |
| RF-DHCP-03 | Consultar concessões ativas | M | lista do arquivo de leases do Kea | ✅ |
| RF-VDI-01 | Catálogo, perfis e cotas | M | perfil autorizado por papel; cota de 1 instância e 2048 MiB por usuário; capacidade de 3072 MiB/3 vCPU | ✅ |
| RF-VDI-02 | Criar instância automaticamente | M | clone vinculado, MAC e identidade próprios, senha própria, progresso visível | ✅ |
| RF-VDI-03 | Validar prontidão e fornecer acesso | M | IP pela concessão Kea + porta 3389 aberta; credencial mostrada só ao dono | ✅ |
| RF-VDI-04 | Desligar, iniciar e excluir | M | exclusão remove só VMs marcadas como instância; base preservada | ✅ |
| RF-VDI-05 | Recuperar falha do agente | M | tarefa "desconhecido" é reconciliada; recursos parciais limpos | ✅ |
| RF-EXT-01 | Gerir compartilhamentos, usuários, grupos e permissões Samba | M | `testparm` antes de aplicar; versão restaurável | ✅ |
| RF-EXT-02 | Cotas por usuário | M | gravação acima da cota rígida recusada (`NT_STATUS_DISK_FULL`) | ✅ |
| RF-EXT-03 | Provar acesso permitido/negado em cliente real | M | casos P1, P2, N1, N2, N3 conforme o esperado | ✅ |
| RF-EXT-04 | Medir leitura/escrita concorrente | M | N = 1, 2, 4, 8, com e sem criptografia; vazão e falhas registradas | ✅ |
| RF-EXT-05 | Falha controlada, correção e reteste do serviço exclusivo | M | diagnóstico e recuperação reproduzíveis | ✅ |
| RF-AUD-01 | Auditoria persistente e imutável | M | UPDATE/DELETE bloqueados por gatilho; trilha consultável depois de sair e entrar | ✅ |
| RF-TAR-01 | Fila de tarefas idempotente com reconciliação | M | repetir a mesma solicitação devolve a mesma tarefa; uma tarefa aberta por recurso | ✅ |

## 3. Requisitos não funcionais

| ID | Requisito | Prior. | Critério de aceitação | Situação |
|---|---|---|---|---|
| RNF-SEG-01 | HTTPS no painel | M | Gunicorn com TLS na 8443; cookie `HttpOnly`, `Secure`, `SameSite=Strict` | ✅ |
| RNF-SEG-02 | Privilégio mínimo | M | web sem sudo; worker com sudo só para 5 scripts fixos que validam os argumentos | ✅ |
| RNF-SEG-03 | Segredos fora do Git, frontend e logs | M | segredos em `/etc/console-n2` (0640); senhas em trânsito cifradas com Fernet e apagadas ao fim da tarefa; auditoria sanitizada | ✅ |
| RNF-SEG-04 | Agente autenticado | M | HMAC-SHA256 com timestamp ±60 s e proteção contra replay; escuta só na host-only | ✅ |
| RNF-SEG-05 | CSP sem script inline | D | cabeçalho `Content-Security-Policy` | ✅ |
| RNF-CON-01 | Confiabilidade das operações | M | sucesso só é mostrado depois da confirmação do worker; timeout vira "desconhecido" | ✅ |
| RNF-DES-01 | Tempo de resposta | D | tarefas simples terminam em menos de 3 s (medido: 74 ms a 2,9 s) | ✅ |
| RNF-DES-02 | Prontidão do laboratório | D | instância P1 pronta em < 60 s (medido: 31 s) | ✅ |
| RNF-LIM-01 | Limites | M | upload até 10 MiB; logs truncados; uma tarefa aberta por recurso | ✅ |
| RNF-MAN-01 | Reprodutibilidade | M | instalação por script idempotente a partir de clone limpo | ✅ (T-DEP) |
| RNF-MAN-02 | Testes automatizados | D | pytest cobrindo validação, autorização e adaptadores | ✅ (84 no Debian) |

---

## 4. Casos de uso

### UC-01 — Criar registro DNS (incremento 1)
- **Ator:** Admin. **Pré-condições:** sessão válida; zonas inicializadas; `named` ativo.
- **Fluxo principal:**
  1. O Admin informa nome, tipo, valor e TTL.
  2. O backend valida e cria a tarefa.
  3. O worker gera as zonas, roda `named-checkzone` e faz o reload.
  4. O worker confere a resposta com `dig` e grava a versão como aplicada.
- **Falha:** se a validação recusar, a versão fica "recusada", as zonas anteriores continuam e o erro aparece no painel. Se o `named` não recarregar, os arquivos anteriores voltam.
- **Resultado:** o Ubuntu resolve o nome com o novo serial, e há evento de auditoria.

### UC-02 — Reservar IP por MAC (incremento 2)
- **Ator:** Admin. **Pré-condições:** DHCP ativado na `enp0s8`.
- **Fluxo:**
  1. Informar MAC, IP e hostname.
  2. Checar conflito com reservas e pool.
  3. Gerar o `kea-dhcp4.conf`, validar com `kea-dhcp4 -t` e recarregar.
  4. O cliente renova e recebe o IP reservado.
- **Falha:** MAC ou IP repetido → recusa com 409. Configuração inválida → versão recusada e o serviço segue com a anterior.
- **Resultado:** a reserva aparece em concessões e no cliente.

### UC-03 — Solicitar instância do laboratório (incremento 3)
- **Ator:** Admin ou Operador. **Pré-condições:** agente ativo; snapshot `v1` da base existe.
- **Fluxo:**
  1. Escolher o perfil.
  2. Admissão: papel, cota e capacidade.
  3. Reserva e tarefa.
  4. O agente faz o clone vinculado, grava a identidade (DMI) e liga a VM.
  5. O worker aguarda a concessão Kea do MAC e a porta 3389.
  6. A instância fica "disponível" e o dono vê o IP e a credencial.
- **Falha:**
  - perfil não autorizado → 403;
  - cota ou capacidade excedida → 409 sem criar nada;
  - falha no clone → recursos parciais removidos e estado "falha";
  - agente sem resposta → "desconhecido" e reconciliação.
- **Resultado:** desktop acessível por RDP, com UUID, dono e senha próprios.

### UC-04 — Dar acesso a um compartilhamento com cota (incremento 4, Samba)
- **Ator:** Admin. **Pré-condições:** disco `/srv/arquivos` montado com quotas.
- **Fluxo:**
  1. Criar o grupo e o usuário (com cota soft/hard).
  2. Criar o compartilhamento com leitura e escrita por usuário/grupo.
  3. `testparm` e reload.
  4. Executar o teste de acesso.
- **Falha:** configuração inválida → versão recusada e include anterior restaurado. Usuário excede a cota → gravação recusada no cliente.
- **Resultado:** permitido e negado conforme a matriz, comprovado no Ubuntu.

### UC-05 — Consultar a auditoria
- **Ator:** Admin (global) ou Operador (só as próprias ações).
- **Fluxo:** filtrar por usuário, recurso, resultado e período. A correlação liga o pedido, a tarefa e a reconciliação.
- **Falha:** o Leitor tenta abrir → 403 e o próprio evento de recusa é gravado.
- **Resultado:** a trilha continua disponível depois de sair e entrar; nenhum evento pode ser alterado.

### UC-06 — Recuperar acesso SSH
- **Ator:** Admin ou Operador. **Pré-condição:** sshd parado ou com falha.
- **Fluxo:** clicar em "Iniciar" no OpenSSH. O worker executa localmente (sudo restrito) e recria `/run/sshd`, valida com `sshd -t`, inicia o serviço e confere a porta 22.
- **Falha:** configuração inválida → não inicia e mostra o erro do `sshd -t`. Contingência: console da VM no VirtualBox.
- **Resultado:** SSH de volta sem usar SSH (testado em T-BASE-03).

### UC-07 — Restaurar uma configuração
- **Ator:** Admin.
- **Fluxo:** abrir as versões e escolher "restaurar". Uma **nova** versão é criada com o conteúdo antigo e passa pela mesma validação.
- **Falha:** a versão antiga não valida mais (por exemplo, dependência removida) → recusada e a atual continua.
- **Resultado:** o valor anterior volta, e o histórico mostra as duas versões.

---

## 5. Rastreabilidade

Formato: requisito → componente → teste → evidência → versão. Os testes estão em
[06-testes.md](06-testes.md) e as evidências em [`evidencias/`](../evidencias/).

| Requisito | Componente | Teste | Evidência | Versão |
|---|---|---|---|---|
| RF-ACE-01/02 | `app/seguranca.py`, `rotas/auth.py` | `tests/test_web.py`; T-SEG | pytest; captura "P2 não autorizado" (operador) | v3.0.0 → v3.4.2 |
| RF-BASE-01 | `app/base`, `infra/sbin/console-base` | T-BASE-01, T-BASE-03 | `evidencias/base/` | v3.4.0 |
| RF-BASE-02 | `console-base config`, migração 005 | `test_base.py::test_config_versionada_e_confirmada`; T-BASE-04/05 | capturas MaxAuthTries 6→3→6 | v3.4.0 |
| RF-BASE-03 | `console-base servico` (`preparar_sshd`) | T-BASE-03 | capturas parado → falha → ativo | **v3.4.1** (defeito D-06) |
| RF-BASE-04 | `console-ssh-op`, setup 8e | T-BASE-02 | capturas identidade/estado/disco | v3.4.0 |
| RF-FTP-01 | `app/base/web.py` (`api_ftp_lista`) | `test_ftp_lista_sem_mlsd`; T-BASE-06 | captura da lista de 5 arquivos + download | **v3.4.2** (D-07) |
| RF-MAIL-01 | `api_email_caixa`, `CONSOLE_CAIXAS` | `test_admin_nao_le_caixa_nao_atribuida`; T-BASE-07 | captura da caixa pedro; operador só vê suporte | v3.4.0 |
| RF-DNS-01..03 | `app/dns`, `console-dns` | `test_dns_config.py`; T-DNS-01/02 (`dns_cliente.sh`) | `evidencias/dns/prova-dns-20261202-102109.txt` (seriais 2026120200 → 03) | v3.1.0 |
| RF-DHCP-01..03 | `app/dhcp`, `console-dhcp` | `test_dhcp_config.py`; T-DHCP-01/02 (`dhcp_cliente.sh`) | `evidencias/dhcp/prova-dhcp-20261202-104935.txt` | v3.2.0 / v3.3.1 |
| RF-VDI-01..05 | `app/lab`, `agente/agente_lab.py` | `test_lab.py`; T-VDI-01..04 | tempos de criação e prontidão, cota, isolamento | v3.3.0 → v3.4.0 |
| RF-EXT-01..03 | `app/samba`, `console-samba` | `test_samba_config.py`; T-EXT-01 (`prova_samba.sh`) | `evidencias/samba/prova-samba-20261202-091410.txt` | v3.0.0 |
| RF-EXT-04 | `tests/ubuntu/experimento_smb.sh` | T-EXT-03 | `evidencias/samba/experimento-smb-20261202-092002.csv` + relatório em [08](08-servico-exclusivo.md) | v3.0.0 |
| RF-AUD-01 | migração 001 (gatilhos), `app/auditoria.py` | `test_web.py`; T-AUD | página Auditoria | v3.0.0 |
| RF-TAR-01 | `app/tarefas.py`, `app/worker.py` | `test_worker.py` | — | v3.0.0 |

## 6. Pendências e limitações

**Pendências de requisito:** nenhuma. Todos os RF e RNF estão atendidos e comprovados (situação em 14/12/2026).

**Limitações conhecidas** (não são defeitos abertos; estão também no README):

| Limitação | Impacto | Onde está descrita |
|---|---|---|
| Certificado TLS autoassinado | o navegador mostra aviso; a impressão digital é conferida na instalação | [07](07-implantacao-operacao.md) |
| Um servidor administrado (`debian`) | o escopo por servidor existe no modelo, mas não há segundo servidor | [03](03-arquitetura.md) |
| Sem expurgo automático de auditoria, sessões revogadas e tentativas de login | a retenção é indefinida | [03 § Retenção](03-arquitetura.md#retenção) |
| Arquivos de usuário Samba removido ficam no disco | retenção deliberada, sem dono nomeado | [03](03-arquitetura.md), [ADR-004](adr/ADR-004-servico-exclusivo-samba.md) |
| Listagem anônima dos nomes de compartilhamento (herdada da N1) | os nomes aparecem; o acesso sem credencial é negado | [08 § Achado de segurança](08-servico-exclusivo.md#achado-de-segurança) |
| RAM por instância medida indiretamente | o consumo é a queda da RAM livre do host | [05](05-implementacao.md) |
| Leitura do experimento servida pelo cache do servidor | a leitura mede rede e CPU, não o disco | [08](08-servico-exclusivo.md#análise) |
| Reprodução feita num clone com a base da N1 presente | instalação num Debian zerado não testada | [07 §6](07-implantacao-operacao.md#6-evidência-de-reprodução-t-dep-14122026) |
| Desenvolvimento em branch única, sem revisão de código por outra pessoa | o enunciado recomenda, mas não exige | [README](../README.md) |
