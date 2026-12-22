PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS account(phone TEXT PRIMARY KEY, officer INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS session(token TEXT PRIMARY KEY, phone TEXT REFERENCES account, expires INTEGER);
CREATE TABLE IF NOT EXISTS application(id INTEGER PRIMARY KEY, owner TEXT REFERENCES account, version INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS revision(id INTEGER PRIMARY KEY, app INTEGER REFERENCES application, num INTEGER, arrival TEXT, preparedOn TEXT, address TEXT, reply INTEGER UNIQUE REFERENCES correction, UNIQUE(app,num));
CREATE TABLE IF NOT EXISTS person(id INTEGER PRIMARY KEY, rev INTEGER REFERENCES revision, name TEXT, birth TEXT, applicant INTEGER, participant INTEGER);
CREATE TABLE IF NOT EXISTS document(id INTEGER PRIMARY KEY, rev INTEGER REFERENCES revision, holder INTEGER REFERENCES person, kind TEXT, number TEXT, filename TEXT, content BLOB);
CREATE TABLE IF NOT EXISTS correction(id INTEGER PRIMARY KEY, rev INTEGER UNIQUE REFERENCES revision, reason TEXT, officer TEXT REFERENCES account);
CREATE TABLE IF NOT EXISTS visit(id INTEGER PRIMARY KEY, rev INTEGER UNIQUE REFERENCES revision, officer TEXT REFERENCES account, matches INTEGER, note TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS registration(id INTEGER PRIMARY KEY, app INTEGER UNIQUE REFERENCES application, visit INTEGER UNIQUE REFERENCES visit, officer TEXT REFERENCES account, number TEXT UNIQUE, created TEXT);
CREATE TABLE IF NOT EXISTS event(id INTEGER PRIMARY KEY, rev INTEGER REFERENCES revision, actor TEXT REFERENCES account, status TEXT, details TEXT, created TEXT);

CREATE TABLE IF NOT EXISTS correction_target(
 request INTEGER NOT NULL REFERENCES correction(id),
 doc INTEGER NOT NULL UNIQUE REFERENCES document(id),
 PRIMARY KEY(request,doc)
);

-- Конкретные поля анкеты и лица, для которых нужны новые документы.
-- Обязательная замена существующей копии хранится отдельно в correction_target.
CREATE TABLE IF NOT EXISTS correction_requirement (
    request INTEGER NOT NULL REFERENCES correction(id),
    code TEXT NOT NULL,
    PRIMARY KEY (request, code)
);

-- Миграция незакрытых запросов старого формата без структурированных пунктов.
-- Не затрагивает запросы на исправление полей или добавление справки.
INSERT OR IGNORE INTO correction_target(request, doc)
SELECT c.id, d.id
FROM correction AS c
JOIN document AS d ON d.rev = c.rev
WHERE d.kind <> 'Дополнительный документ'
  AND NOT EXISTS (SELECT 1 FROM revision AS r WHERE r.reply = c.id)
  AND NOT EXISTS (SELECT 1 FROM correction_requirement AS q WHERE q.request = c.id)
  AND NOT EXISTS (SELECT 1 FROM correction_target AS t WHERE t.request = c.id);
