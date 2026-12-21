"""Одна транзакция на команду. Все права проверяются на сервере."""
import secrets
import time
from domain import (OFFICER, REVIEW, FIX, WAIT, DONE, clean, deadlines, decode_file,
                    now, phone_number, require, validate)


class Service:
    def __init__(self, db, token):
        self.db = db
        self.token = token
        self.user = self.one('''SELECT a.* FROM account a JOIN session s ON s.phone=a.phone
                                WHERE s.token=? AND s.expires>?''', token, time.time())

    def one(self, sql, *args):
        row = self.db.execute(sql, args).fetchone()
        return dict(row) if row else None

    def rows(self, sql, *args):
        return [dict(row) for row in self.db.execute(sql, args)]

    def insert(self, sql, *args):
        return self.db.execute(sql, args).lastrowid

    def login(self, data, signup):
        phone = phone_number(data['phone'])
        require(data['code'] == '123456', 'Неверный код')
        account = self.one('SELECT * FROM account WHERE phone=?', phone)
        if signup:
            require(not account and phone != OFFICER, 'Номер уже зарегистрирован. Выберите вход')
            self.insert('INSERT INTO account VALUES (?,0)', phone)
        else:
            require(account, 'Сначала зарегистрируйтесь')
        token = secrets.token_urlsafe(32)
        self.db.execute('DELETE FROM session WHERE token=? OR expires<=?', (self.token, time.time()))
        self.insert('INSERT INTO session VALUES (?,?,?)', token, phone, int(time.time()) + 28800)
        return token

    def revision(self, app, form, prev=None):
        if prev and prev['preparedOn']:
            require(form.get('preparedOn') == prev['preparedOn'], 'Дата готовности исходного комплекта уже зафиксирована')
        people = validate(form)
        reply = None
        if prev:
            reply = self.one('SELECT id FROM correction WHERE rev=?', prev['id'])['id']
            require(form['reply'] == reply)
        rev = self.insert('INSERT INTO revision(app,num,arrival,preparedOn,address,reply) VALUES (?,?,?,?,?,?)',
                          app, prev['num'] + 1 if prev else 1, form['arrival'], form['preparedOn'], clean(form['address']), reply)

        def attach(doc, holder, kind, old_holder=None):
            # Отсутствие поля data означает сохранение прежней копии.
            # Явно переданные пустые данные означают ошибку замены.
            if 'data' in doc:
                require(isinstance(doc['data'], str) and doc['data'], 'Выбран пустой файл (0 байт)')
                filename, content = decode_file(doc)
            else:
                require(prev and doc.get('id'), 'Добавьте файл документа')
                old = self.one('SELECT * FROM document WHERE id=? AND rev=? AND kind=? AND holder IS ?',
                               doc['id'], prev['id'], kind, old_holder)
                require(old, 'Файл не относится к этой версии')
                filename, content = old['filename'], old['content']
            self.insert('INSERT INTO document(rev,holder,kind,number,filename,content) VALUES (?,?,?,?,?,?)',
                        rev, holder, kind, clean(doc['number'], 80), filename, content)

        attach(form['certificate'], None, 'Свидетельство')
        for index, person in enumerate(people):
            holder = self.insert('INSERT INTO person(rev,name,birth,applicant,participant) VALUES (?,?,?,?,?)',
                                 rev, clean(person['name']), person['birth'], index == form['applicant'], index == 0)
            attach(person['identity'], holder, 'Удостоверение', person.get('id'))
            if index:
                attach(person['family'], holder, 'Документ члена семьи', person.get('id'))
            # У нового снимка собственные записи документов. Старый снимок неизменен.
            if prev and person.get('id'):
                require(self.one('SELECT id FROM person WHERE id=? AND rev=?', person['id'], prev['id']),
                        'Человек не относится к предыдущей версии')
                self.db.execute('''INSERT INTO document(rev, holder, kind, number, filename, content)
                                   SELECT ?, ?, kind, number, filename, content FROM document
                                   WHERE rev=? AND holder=? AND kind=?''',
                                (rev, holder, prev['id'], person['id'], 'Дополнительный документ'))
            extras = person.get('extras', [])
            require(isinstance(extras, list), 'Проверьте список дополнительных документов')
            for doc in extras:
                require(isinstance(doc, dict) and 'data' in doc, 'Выберите дополнительный файл')
                attach(doc, holder, 'Дополнительный документ')
        self.event(rev, REVIEW, f'Ответ на запрос № {reply}' if reply else 'Комплект принят')

    def event(self, rev, status, details):
        self.insert('INSERT INTO event(rev,actor,status,details,created) VALUES (?,?,?,?,?)',
                    rev, self.user['phone'], status, details, now())

    def case(self, app):
        case = self.one('SELECT * FROM application WHERE id=?', app)
        require(case and (self.user['officer'] or case['owner'] == self.user['phone']))
        return case

    def change(self, action, data):
        require(self.user)
        officer = self.user['officer']
        if action == 'submit':
            require(not officer)
            app = self.insert('INSERT INTO application(owner) VALUES (?)', self.user['phone'])
            self.revision(app, data)
            return app
        app = data['id']
        case = self.case(app)
        require(case['version'] == data['version'], 'Данные изменились. Обновите страницу')
        rev = self.one('SELECT * FROM revision WHERE app=? ORDER BY num DESC LIMIT 1', app)
        rid = rev['id']
        status = self.one('SELECT status FROM event WHERE rev=? ORDER BY id DESC LIMIT 1', rid)['status']
        actor = self.user['phone']
        if action == 'reply':
            require(not officer and status == FIX)
            self.revision(app, data, rev)
        elif action == 'invite':
            require(officer and status == REVIEW)
            self.event(rid, WAIT, 'Явитесь с оригиналами · ' + clean(data['note']))
        elif action == 'correct':
            require(officer and status in (REVIEW, WAIT))
            reason = clean(data['note'])
            if status == WAIT:
                require(data.get('present') is True, 'Подтвердите явку')
                self.insert('INSERT INTO visit(rev,officer,matches,note,created) VALUES (?,?,0,?,?)',
                            rid, actor, reason, now())
            request = self.insert('INSERT INTO correction(rev,reason,officer) VALUES (?,?,?)', rid, reason, actor)
            self.event(rid, FIX, f'Запрос № {request} · {reason}')
        elif action == 'register':
            require(officer and status == WAIT and data.get('present') is True and data.get('matches') is True,
                    'Подтвердите явку и соответствие оригиналов')
            visit = self.insert('INSERT INTO visit(rev,officer,matches,note,created) VALUES (?,?,1,?,?)',
                                rid, actor, 'Оригиналы совпадают', now())
            number = f'УВМ-{now()[:4]}-{app:05}'
            self.insert('INSERT INTO registration(app,visit,officer,number,created) VALUES (?,?,?,?,?)',
                        app, visit, actor, number, now())
            self.event(rid, DONE, number)
        else:
            raise ValueError('Неизвестная операция')
        updated = self.db.execute('UPDATE application SET version=version+1 WHERE id=? AND version=?',
                                  (app, case['version']))
        require(updated.rowcount == 1, 'Обновите страницу')
        return app

    def detail(self, app):
        case = self.case(app)
        case['events'] = self.rows('''SELECT e.*, r.num FROM event e JOIN revision r ON r.id=e.rev
                                      WHERE r.app=? ORDER BY e.id''', app)
        # Момент подачи хранится отдельно от даты готовности документов.
        case['submittedOn'] = case['events'][0]['created'][:10]
        case['status'] = case['events'][-1]['status']
        case['result'] = self.one('SELECT number,created FROM registration WHERE app=?', app)
        case['revisions'] = self.rows('SELECT * FROM revision WHERE app=? ORDER BY num DESC', app)
        for rev in case['revisions']:
            rid = rev['id']
            rev['dates'] = deadlines(rev['arrival'])
            rev['people'] = self.rows('SELECT * FROM person WHERE rev=? ORDER BY id', rid)
            rev['docs'] = self.rows('SELECT id,holder,kind,number,filename FROM document WHERE rev=?', rid)
            rev['request'] = self.one('SELECT * FROM correction WHERE rev=?', rid)
        return case

    def state(self):
        cases = []
        if self.user:
            ids = self.rows('SELECT id FROM application WHERE owner=? OR ?=1 ORDER BY id DESC',
                            self.user['phone'], self.user['officer'])
            cases = [self.detail(row['id']) for row in ids]
        return dict(user=self.user, cases=cases, today=now()[:10])

    def download(self, doc):
        require(self.user)
        row = self.one('''SELECT d.content,d.filename,r.app FROM document d
                          JOIN revision r ON d.rev=r.id WHERE d.id=?''', doc)
        require(row)
        self.case(row['app'])
        return row
