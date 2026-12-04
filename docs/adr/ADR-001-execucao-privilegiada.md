# ADR-001 — Comunicação remota e execução privilegiada

**Situação:** aceita (v3.0.0; ampliada na v3.4.0) · **Responsável:** Pedro Lucas

## Contexto
O console precisa alterar arquivos de `/etc` e controlar unidades systemd, o que exige root. O enunciado
(7.1) proíbe que a aplicação web rode como root ou tenha sudo irrestrito. Ele também pede um executor
autenticado, verificação da identidade do servidor SSH e um modo de recuperar o acesso. A base da N1
executava comandos por SSH com uma chave sem verificar o host.

## Alternativas
1. **Web chama `sudo` direto.** Simples, mas a conta exposta à rede passaria a ter privilégio. Rejeitada.
2. **SSH como root (ou sudoer) para tudo.** Funciona com vários servidores, mas, se o próprio SSH cair, o console perde o meio de religá-lo. Além disso, a chave dá shell completo.
3. **Fila no banco + worker local (conta `consolexec`) com `sudo -n` restrito a scripts fixos que validam os argumentos**, e SSH por chave apenas para operações predefinidas de leitura (conta `consolessh` com `command=` forçado).

## Escolha
Alternativa 3.

## Justificativa
- O web (`console`) não tem nenhum privilégio. Se for comprometido, o atacante só cria pedidos, e cada pedido ainda passa pela validação do script root.
- O sudoers lista 5 caminhos. Cada script recusa argumentos fora do domínio (nomes, faixas, IPs, MACs) e nunca passa entrada para um shell.
- A recuperação do SSH não depende do SSH (comprovada em T-BASE-03).
- O SSH continua demonstrado como exige o enunciado, com chave ed25519, `known_hosts` fixado (`StrictHostKeyChecking=yes`), `restrict` e `from=`.

## Consequências
- (+) Separação clara de privilégios e auditoria das tarefas.
- (−) Administrar outro servidor exigiria levar os scripts e um executor até ele. O campo `servidor` já existe na tarefa, mas só `debian` está implementado.
- (−) Toda nova operação exige mudar o script root e o sudoers, de propósito.
