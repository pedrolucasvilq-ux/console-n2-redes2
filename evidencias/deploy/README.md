# Evidências — reprodução em clone limpo (T-DEP, 14/12/2026, v3.4.5)

| Arquivo | Passo | Resultado |
|---|---|---|
| T-DEP-01-clone-console-removido | clone `Debian-reproducao`, console removido | `/etc/console-n2` inexistente; `/opt` só com VBoxGuestAdditions |
| T-DEP-02-setup-final-saude-v3.4.5 | `deploy/setup.sh` a partir do repositório | passo 10/10; serviços ativos; `/saude` versão 3.4.5, worker_ok |
| T-DEP-03-servicos-ativos | `systemctl is-active …` | 5 × active |
| T-DEP-04-pytest-84-passed-no-clone | pytest num venv novo | 84 passed |

Procedimento e limitações em [docs/07 §6](../../docs/07-implantacao-operacao.md#6-evidência-de-reprodução-t-dep-14122026).
