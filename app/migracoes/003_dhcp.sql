-- Migracao 003: modulo DHCP (Kea DHCPv4). Reservas efetivas e versoes da configuracao gerada.

CREATE TABLE dhcp_reserva (
    mac        TEXT PRIMARY KEY,           -- normalizado aa:bb:cc:dd:ee:ff
    ip         TEXT UNIQUE NOT NULL,
    hostname   TEXT NOT NULL DEFAULT '',
    descricao  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE dhcp_versao (
    id         INTEGER PRIMARY KEY,
    numero     INTEGER UNIQUE NOT NULL,
    estado     TEXT NOT NULL,              -- lista de reservas
    conteudo   TEXT NOT NULL,              -- kea-dhcp4.conf (JSON) gerado
    sha256     TEXT NOT NULL,
    situacao   TEXT NOT NULL CHECK (situacao IN ('pendente', 'aplicada', 'recusada', 'falha')),
    atual      INTEGER NOT NULL DEFAULT 0,
    motivo     TEXT,
    origem     TEXT NOT NULL,
    usuario    TEXT NOT NULL,
    tarefa_id  INTEGER REFERENCES tarefa(id),
    criada     TEXT NOT NULL
);
