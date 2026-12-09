-- Runs of the scheduled tasks (petka.beh): one row per `usneseni beh <úloha>`, written also when
-- the task crashes; the watchdog (`hlidac`) keeps its own rows (uloha = 'hlidac', last 7 days).
CREATE TABLE IF NOT EXISTS beh (
    id bigserial PRIMARY KEY,
    uloha text NOT NULL,
    zacatek timestamptz NOT NULL,
    konec timestamptz,
    ok boolean NOT NULL,
    kod integer NOT NULL DEFAULT 0,
    souhrn text NOT NULL DEFAULT '',
    polozky jsonb NOT NULL DEFAULT '[]',   -- needs a person: [{text, url?}]
    chyby jsonb NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS beh_uloha_zacatek ON beh (uloha, zacatek DESC);
