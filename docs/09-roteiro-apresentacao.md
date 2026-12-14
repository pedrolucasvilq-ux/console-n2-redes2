# 09 — Roteiro da apresentação (10 minutos)

Versão apresentada: aplicação 3.4.5, tag de avaliação **`entrega-n2`** (conferir o hash com `git rev-parse --short entrega-n2`).

## Preparação (antes de entrar na sala; nada de instalar durante a apresentação)

| Onde | O quê |
|---|---|
| Windows | ligar `Debian 1` e depois `Ubuntu 1`; iniciar o agente (`Start-Process pyw …`); conferir `Get-Process pythonw` |
| Debian | `systemctl is-active console-web console-worker smbd named kea-dhcp4-server` → todos `active` |
| Navegador | aba 1: console como **admin**; aba anônima: console como **operador** |
| Console | uma instância P1 **já criada e disponível** (plano B, caso a criação passe do tempo) |
| Console | instância anterior excluída, para que a cota permita uma nova solicitação ao vivo |
| Ubuntu | terminal aberto na pasta dos scripts (`prova_samba.sh`, `dns_cliente.sh`, `dhcp_cliente.sh`); Remmina aberto |
| Arquivos | CSV e tabela do experimento abertos em [08](08-servico-exclusivo.md); repositório no GitHub aberto |
| GitHub | logado no navegador; repositório **privado**. Na hora, dar acesso ao professor: Settings → Collaborators → Add people → usuário dele (Read, se houver a opção). Ele aceita pelo e-mail ou por `github.com/pedrolucasvilq-ux/console-n2-redes2/invitations` |

## Roteiro

| Tempo | Bloco | O que mostrar | O que falar |
|---|---|---|---|
| 0:00–1:00 | Problema e arquitetura | README (diagrama) | Serviços operados por comandos manuais. O console centraliza tudo com papéis, auditoria e versões. Web sem privilégio → fila → worker com sudo restrito. No Campus: laboratório de redes e pastas de projetos |
| 1:00 | **Iniciar o provisionamento** | Laboratório → solicitar **P1** | "A criação roda em segundo plano; volto a ela no bloco 3." |
| 1:00–3:00 | DNS e DHCP | DNS → criar `apresentacao` A .10 → Concluída → no Ubuntu `dig apresentacao.empresa.test` (serial novo) → tentar remover `site` (bloqueado pelo CNAME). DHCP → concessões e reserva do Ubuntu (.20) → no Ubuntu `dhcp_cliente.sh` | validação nativa antes de aplicar; serial crescente; reserva por MAC; o Kea escuta só na rede interna |
| 3:00–6:00 | Laboratório virtual | estado da solicitação (progresso real) → *Acesso* → Remmina com o IP e a senha → abrir um programa no desktop. Se passar do tempo: usar a instância pronta e mostrar o estado real da nova. Operador (aba anônima): pedir **P2** → "não autorizado"; ver que não enxerga a instância do admin | clone vinculado em ~40 s; identidade própria (hostname, senha, chaves); prontidão por DHCP + porta 3389; cota de 1 instância; capacidade de 3 GiB |
| 6:00–8:00 | Samba (opção 9) | no Ubuntu: `bash prova_samba.sh` (P1, P2, N1–N3, Q1, Q2 conforme) → no console, mostrar compartilhamento e cotas → tabela do experimento | permitido/negado por usuário; cota rígida → `DISK_FULL`; experimento: a escrita satura em ~240 MiB/s a partir de 4 clientes; criptografia exigida sem custo visível até 4 e −87% com 8 (gráfico em docs/08); a primeira leitura, pela média, estava errada, e a mediana a corrigiu |
| 8:00–9:00 | Autorização, auditoria e recuperação | Auditoria filtrada (recusa do operador, tarefas, reconciliação) → Serviços da base: SSH **Parar** → teste de conexão falha → **Iniciar** volta | auditoria só de inserção; o "Iniciar" do SSH não usa SSH (defeito D-06 encontrado no teste e corrigido na 3.4.1) |
| 9:00–10:00 | Repositório e conclusão | GitHub: tags v2-base → v3.4.2, `docs/`, `evidencias/`, `docs/06-testes.md` (defeitos) | histórico real por versão; limitações: certificado autoassinado, sem expurgo de auditoria, listagem anônima do Samba herdada |

## Plano B
| Problema | Ação |
|---|---|
| Criação da instância demora | mostrar a tarefa em andamento e usar a instância pré-criada |
| Agente fora | mostrar "agente indisponível" (é recuperação esperada), reiniciar com `Start-Process pyw …` e mostrar a reconciliação |
| Ubuntu sem IP | `sudo nmcli con up netplan-enp0s3` |
| Algo quebrou | restaurar a versão anterior pelo console; isso também demonstra a recuperação |
