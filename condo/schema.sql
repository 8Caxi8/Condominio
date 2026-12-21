CREATE TABLE IF NOT EXISTS fracoes (
	letra       TEXT PRIMARY KEY,
	andar       TEXT NOT NULL,
	permilagem  INTEGER NOT NULL CHECK (permilagem > 0)
);

CREATE TABLE IF NOT EXISTS pessoas (
	id          INTEGER PRIMARY KEY,
	nome_comp   TEXT NOT NULL,
	nome_curto  TEXT NOT NULL,
	username    TEXT NOT NULL UNIQUE COLLATE NOCASE,
	nif         TEXT UNIQUE,
	telefone    TEXT,
	email       TEXT UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS pessoa_fracao (
	pessoa_id   INTEGER NOT NULL REFERENCES pessoas(id),
	fracao      TEXT    NOT NULL REFERENCES fracoes(letra),
	papel       TEXT    NOT NULL DEFAULT 'proprietario'
	            CHECK (papel IN ('proprietario', 'usufrutuario', 'inquilino')),
    desde       TEXT,
	PRIMARY KEY (pessoa_id, fracao)
);

CREATE TABLE IF NOT EXISTS contas (
	pessoa_id 		INTEGER PRIMARY KEY REFERENCES pessoas(id),
	login			TEXT NOT NULL UNIQUE COLLATE NOCASE,
	password_hash 	TEXT NOT NULL,
	papel			TEXT NOT NULL DEFAULT 'condomino'
					CHECK (papel IN ('condomino', 'admin')),
	criada			TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS convites (
    token_hash TEXT PRIMARY KEY,
    pessoa_id INTEGER NOT NULL REFERENCES pessoas(id),
    criado TEXT NOT NULL,
    expira TEXT NOT NULL,
    usado TEXT
);
