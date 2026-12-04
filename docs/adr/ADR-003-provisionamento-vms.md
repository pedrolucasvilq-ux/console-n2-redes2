# ADR-003 — Provisionamento do laboratório virtual

**Situação:** aceita (v3.3.0)

## Contexto
O hipervisor (VirtualBox) roda no host Windows, fora do Debian. A seção 8.3 pede criação automática
pelo console, com identidade própria por instância, cota, capacidade, prontidão e recuperação, e
proíbe expor o hipervisor sem controle.

## Alternativas
1. **SSH do Debian para o Windows** (OpenSSH Server) e `VBoxManage` livre. Exige um serviço a mais no host e dá shell completo.
2. **API web do VirtualBox (vboxwebsrv).** Superfície grande e autenticação fraca para o caso.
3. **Agente HTTP mínimo em Python no host**, com operações delimitadas (inventariar, criar, iniciar, desligar, excluir, limpar DMI), autenticado por HMAC-SHA256 com janela de tempo e anti-replay, escutando só na host-only e rodando como usuário comum.

Para a criação: clone completo (lento, ~GBs) ou **clone vinculado** de um snapshot.

## Escolha
Agente (3) + **clone vinculado do snapshot `v1`** da `BASE-LAB-DEBIAN`. A identidade de cada instância
(hostname, senha do usuário `aluno`, novas chaves SSH e certificado xrdp) vai no **número de série DMI**
(`lab:<nome>:<senha base64>`). A unidade `lab-primeiro-boot` aplica essa identidade e, depois, o
console apaga a senha do DMI.

## Justificativa
- Criação em 35–46 s e disco incremental pequeno.
- O agente só toca VMs com nome `lab-` **e** marca `lab/papel=instancia`, o que protege a base, o Debian e o Ubuntu (T-VDI-04).
- A prontidão é verificada de fora: concessão Kea do MAC + porta 3389.
- A operação de criação tem identificador próprio, o que permite reconciliar depois de timeout (T-VDI-03).

## Consequências
- (+) Nenhum acesso amplo ao host. A chave fica fora do Git, em dois arquivos.
- (−) O agente precisa estar rodando no Windows (sem serviço do Windows; iniciado com `pyw`).
- (−) Clones vinculados dependem do snapshot `v1`: atualizar a imagem exige um novo snapshot e uma nova versão no catálogo.
- (−) A senha passa pelo DMI durante o primeiro boot; o risco é mitigado apagando-a logo depois.
