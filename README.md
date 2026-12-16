# Console Integrado N2 — Redes de Computadores II (IFCE Campus Acopiara)

Console web para operar, a partir de um só lugar e com autorização e auditoria, os serviços de rede do
servidor Debian do laboratório:

- **base preservada:** Apache, FTP (vsftpd), e-mail (Postfix/Dovecot) e SSH;
- **incremento 1:** DNS interno (BIND 9);
- **incremento 2:** DHCP com concessões e reservas (Kea DHCPv4);
- **incremento 3:** laboratório virtual sob demanda (agente no host Windows e VirtualBox);
- **incremento 4, serviço exclusivo (opção 9):** arquivos em rede com **Samba (SMB)**, com permissões,
  cotas, prova de acesso permitido/negado e medição de leitura/escrita concorrente.

| | |
|---|---|
| Responsável | Pedro Lucas (Engenharia de Software, S4) |
| Versão | aplicação **3.4.5** (tag `v3.4.5`); tag de avaliação **`entrega-n2`** (commit final com documentação e evidências) |
| Situação | concluído: todos os testes de aceitação aprovados com evidência (14/12/2026); limitações na seção [Limitações](#limitações-e-pendências) |

## Problema

A empresa fictícia do enunciado opera arquivos, correio e acesso remoto por comandos manuais, e o
conhecimento fica concentrado em poucas pessoas. O console permite que usuários autorizados façam essas
operações sem ter shell de root e sem decorar comandos. Cada ação deixa uma trilha de auditoria, e cada
configuração vira uma versão que pode ser restaurada.

## Funcionalidades

| Área | O que o console faz |
|---|---|
| Sessão e acesso | login com limite de tentativas; sessão no servidor (expira por tempo absoluto e por inatividade); CSRF; papéis Admin, Operador e Leitor com escopo por servidor |
| Visão geral | CPU, memória, disco e estado de 8 serviços com atualização periódica; logs do journal |
| Base | iniciar, parar e reiniciar Apache, vsftpd, Postfix, Dovecot e SSH; uma configuração validada, versionada e restaurável por serviço; SSH por chave com comando forçado; teste HTTP; upload, listagem e download FTP pelo backend; envio SMTP e histórico IMAP das caixas atribuídas |
| DNS | registros A, CNAME, MX e TXT com PTR opcional; validação `named-checkzone`; serial crescente; versões e restauração; consulta pelo painel |
| DHCP | ativação do escopo, reservas por MAC com detecção de conflito, concessões ativas, versões e restauração |
| Laboratório | catálogo, perfis P1/P2 por papel, cota por usuário, capacidade do host, criação automática por clone vinculado, progresso, prontidão (RDP), credencial própria por instância, desligar, iniciar e excluir |
| Samba (opção 9) | compartilhamentos com leitura e escrita por usuário/grupo, usuários e grupos, cotas soft/hard em disco dedicado, criptografia SMB3 por compartilhamento, `full_audit`, versões e restauração, teste de acesso |
| Operações | fila de tarefas idempotente; estados solicitada → em execução → concluída/falha/desconhecido; reconciliação automática |
| Auditoria | trilha somente de inserção (gatilhos no banco), filtrável, com correlação entre pedido, tarefa e resultado |

## Arquitetura resumida

```mermaid
flowchart LR
  N["Navegador"] -->|"HTTPS 8443"| W["console-web<br/>Gunicorn/Flask<br/>conta console, sem sudo"]
  W <--> DB[("SQLite<br/>/var/lib/console-n2")]
  K["console-worker<br/>conta consolexec"] <--> DB
  K -->|"sudo -n restrito"| S["/usr/local/sbin/console-*<br/>samba, dns, dhcp, base, sistema"]
  S --> SV["smbd · named · kea · apache2<br/>vsftpd · postfix · dovecot · sshd"]
  K -->|"SSH por chave, comando forçado"| SSH["consolessh@debian"]
  K -->|"HTTP + HMAC 8765, rede host-only"| AG["agente no Windows"] --> VB["VirtualBox"]
```

O web **só registra pedidos**. Quem executa é o worker, e o banco só muda depois que a operação é
confirmada. Os detalhes estão em [docs/03-arquitetura.md](docs/03-arquitetura.md).

## Execução rápida

No servidor **Debian 13**, com o usuário `pedro` e a partir de um clone limpo:

```bash
git clone https://github.com/pedrolucasvilq-ux/console-n2-redes2.git console-n2 && cd console-n2
sudo bash deploy/setup.sh
```

O script é idempotente. Ele instala os pacotes, cria as contas técnicas, gera os segredos fora do Git em
`/etc/console-n2`, cria o certificado TLS, o sudoers, o disco de arquivos com cotas, as zonas DNS, a
configuração inicial do Kea, aplica as migrações, cria os usuários iniciais e ativa as unidades systemd.
No final, roda o teste de saúde.

Depois da instalação, o console fica em:
- `https://192.168.56.10:8443`, pelo Windows (rede host-only);
- `https://192.168.100.10:8443`, pela rede interna do laboratório.

Dependências Python: [`requirements.txt`](requirements.txt) (faixas) e [`requirements.lock`](requirements.lock)
(versões exatas implantadas).

O procedimento completo, incluindo o agente do Windows, atualização e reversão, está em
[docs/07-implantacao-operacao.md](docs/07-implantacao-operacao.md).

## Testes

```bash
python3 -m pytest -q tests        # v3.4.5: 84 aprovados no Debian (83 + 1 ignorado fora dele)
```

Os scripts do cliente real (Ubuntu) ficam em `tests/ubuntu/`: `prova_samba.sh`, `experimento_smb.sh`,
`dns_cliente.sh` e `dhcp_cliente.sh`. O plano e os resultados estão em
[docs/06-testes.md](docs/06-testes.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [01 – Visão, requisitos e rastreabilidade](docs/01-visao-requisitos.md) | problema, escopo, RF/RNF, casos de uso, matriz requisito → componente → teste → evidência → versão |
| [02 – Infraestrutura e VMs](docs/02-infraestrutura.md) | VMs, endereçamento, topologia, portas, dependências, recriação, migração do cliente para DHCP |
| [03 – Arquitetura, dados e segurança](docs/03-arquitetura.md) | componentes, implantação, fronteiras de confiança, modelo de dados, permissões, auditoria, segredos, recuperação |
| [04 – Contrato da API](docs/04-api.md) | rotas, parâmetros, autenticação, respostas, erros, timeout, idempotência |
| [05 – Implementação e configuração](docs/05-implementacao.md) | organização do código, contas técnicas, arquivos, unidades, agente, catálogo e perfis |
| [06 – Testes](docs/06-testes.md) | plano, resultados, defeitos encontrados e corrigidos |
| [07 – Implantação e operação](docs/07-implantacao-operacao.md) | clone limpo, atualização, backup, reversão, manual operacional |
| [08 – Serviço exclusivo (opção 9) e experimento](docs/08-servico-exclusivo.md) | registro da opção, operações, testes e relatório do experimento SMB |
| [09 – Roteiro da apresentação](docs/09-roteiro-apresentacao.md) | demonstração de 10 minutos |
| [ADRs](docs/adr/) | decisões de arquitetura |
| [Evidências](evidencias/) | capturas e saídas sanitizadas, ligadas aos testes |

## Limitações e pendências

- O certificado TLS é autoassinado, então o navegador mostra um aviso.
- O console administra **um** servidor (`debian`). O escopo por servidor já existe no modelo de dados.
- Não há expurgo automático de auditoria, sessões revogadas e tentativas de login: a retenção é indefinida
  (ver [docs/03](docs/03-arquitetura.md#retenção)).
- Ao remover um usuário Samba, os arquivos dele continuam no disco e ficam sem dono nomeado.
- A listagem anônima de compartilhamentos Samba continua exposta pela configuração herdada da N1 (`map to guest`, `[homes]`); os nomes aparecem, mas o acesso sem credencial é negado (ver [docs/08](docs/08-servico-exclusivo.md#achado-de-segurança)).
- No laboratório, a RAM consumida por instância é medida indiretamente, pela queda da RAM livre do host.
- Desenvolvimento em branch única (`main`), sem revisão de código por outra pessoa; o histórico é registrado por versão e tag.
- A reprodução (T-DEP) foi feita num clone da VM com a base da N1 já presente; uma instalação num Debian zerado não foi testada (ver [docs/07 §6](docs/07-implantacao-operacao.md#6-evidência-de-reprodução-t-dep-14122026)).

## Autoria

O código do console v3 foi desenvolvido por Pedro Lucas com assistência de uma ferramenta de IA. As
decisões, a validação em VMs e os testes de aceitação foram executados pelo responsável.
