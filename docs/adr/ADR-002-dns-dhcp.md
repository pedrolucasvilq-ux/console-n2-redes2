# ADR-002 — DNS e DHCP

**Situação:** aceita (v3.1.0 e v3.2.0)

## Contexto
O enunciado pede DNS interno com registros gerenciados, validação, versões e restauração (8.1), e DHCP
com concessões e reservas (8.2), sem interferir em outras redes. O laboratório também precisa saber o IP
de cada instância nova.

## Alternativas
1. **dnsmasq** (DNS + DHCP em um processo). Leve, mas a validação, as zonas reversas, o serial e o MX são menos explícitos, e a concessão fica em um formato próprio.
2. **BIND 9 + ISC DHCP.** O ISC DHCP está descontinuado (fim de manutenção em 2022).
3. **BIND 9 + Kea DHCPv4.** Ambos são ISC e atuais. Têm validadores nativos (`named-checkzone`, `kea-dhcp4 -t`), configuração em texto e JSON fácil de gerar, e o Kea grava as concessões em CSV legível.

## Escolha
Alternativa 3. O console **gera** os arquivos a partir do banco (zonas com serial `YYYYMMDDnn` sempre
crescente, inclusive ao restaurar; `kea-dhcp4.conf`) e aplica só depois da validação nativa.

## Justificativa
- A validação nativa evita aplicar configuração quebrada (RF-DNS-01, RF-DHCP-01).
- O Kea escuta **só** em `enp0s8` (rede interna), sem gateway, sem tocar na NAT nem na host-only.
- O laboratório obtém o IP da instância pela concessão do MAC no CSV do Kea, sem precisar de agente dentro da VM.
- O BIND escuta só em 127.0.0.1 e 192.168.100.10, com consulta e recursão limitadas à rede do laboratório.

## Consequências
- (+) Versões e restauração uniformes nos dois serviços.
- (−) Edições manuais nos arquivos gerados são sobrescritas; o coletor acusa a divergência.
- (−) A v3.3.0 sobrescrevia o `kea-dhcp4.conf` ativo ao reinstalar (defeito D-03, corrigido na v3.3.1).
