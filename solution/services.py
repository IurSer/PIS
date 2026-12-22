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

    def options(self, rid):
        """Сервер формирует допустимые требования по конкретной версии."""
        fields = {
            'address': 'Адрес проживания',
            'arrival': 'Дата прибытия',
            'preparedOn': 'Дата готовности комплекта',
            'members': 'Состав семьи',
            'applicant': 'Кто подаёт заявление',
        }
        extras = {}
        for person in self.rows('SELECT id, name FROM person WHERE rev=? ORDER BY id', rid):
            key, name = person['id'], person['name']
            fields[f'name:{key}'] = f'ФИО · {name}'
            fields[f'birth:{key}'] = f'Дата рождения · {name}'
            extras[f'extra:{key}'] = f'Дополнительный документ · {name}'
        for doc in self.rows('SELECT id, kind, number FROM document WHERE rev=? ORDER BY id', rid):
            fields[f"number:{doc['id']}"] = f"Номер · {doc['kind']} № {doc['number']}"
        return dict(fields=fields, extras=extras)

    def requirements(self, request):
        rows = self.rows('SELECT code FROM correction_requirement WHERE request=? ORDER BY code', request)
        return [row['code'] for row in rows]

    def targets(self, request):
        rows = self.rows('SELECT doc FROM correction_target WHERE request=?', request)
        return [r['doc'] for r in rows]

    def check_reply(self, prev, form, reply, changed):
        """Каждый запрошенный пункт должен быть выполнен независимо от остальных."""
        people = form['people']
        before = self.rows('SELECT * FROM person WHERE rev=?', prev['id'])
        current = {p['id']: p for p in people if p.get('id')}
        for field in ('arrival', 'preparedOn', 'address'):
            if clean(form[field]) != prev[field]:
                changed.add(field)
        if set(current) != {p['id'] for p in before} or len(people) != len(before):
            changed.add('members')
        applicant = next(p['id'] for p in before if p['applicant'])
        if people[form['applicant']].get('id') != applicant:
            changed.add('applicant')
        for person in before:
            key = person['id']
            if key in current:
                for field in ('name', 'birth'):
                    if clean(current[key][field]) != person[field]:
                        changed.add(f'{field}:{key}')

        options = self.options(prev['id'])
        labels = {**options['fields'], **options['extras']}
        for code in self.requirements(reply):
            require(code in changed, 'Не выполнено требование: ' + labels[code])

    def revision(self, app, form, prev=None):
        people = validate(form)
        reply = None
        if prev:
            reply = self.one('SELECT id FROM correction WHERE rev=?', prev['id'])['id']
            require(form['reply'] == reply)
        # Сначала собираем весь комплект. До конца проверки нет записей новой версии.
        old_docs = {d['id']: d for d in self.rows('SELECT * FROM document WHERE rev=?', prev['id'])} if prev else {}
        targets = set(self.targets(reply)) if prev else set()
        changed = set()
        additions = []
        pending = []
        seen = set()

        def collect(doc, index, kind, owner=None, prior=None):
            require(isinstance(doc, dict), 'Отсутствует документ: ' + kind)
            if prior is None and kind != 'Дополнительный документ':
                prior = next((d for d in old_docs.values() if d['kind'] == kind and d['holder'] == owner), None)
            old_id = prior['id'] if prior else None
            if doc.get('id'):
                require(doc['id'] == old_id, 'Документ другого человека или версии')
            number = clean(doc.get('number'), 80)
            if prior and number != prior['number']:
                changed.add(f'number:{old_id}')
            if 'data' in doc:
                require(isinstance(doc['data'], str) and doc['data'], 'Выбран пустой файл (0 байт)')
                filename, content = decode_file(doc)
                is_extra = kind == 'Дополнительный документ' and prior is None
                if is_extra and prev:
                    require(all(content != d['content'] for d in old_docs.values()),
                            'Для дополнения нужен новый файл, а не прежняя копия')
                    additions.append(content)
                    changed.add(f'extra:{owner}')
                if old_id in targets:
                    require(doc.get('id') == old_id, 'Укажите заменяемый документ')
                    require(all(content != d['content'] for d in old_docs.values()),
                            'Нужна новая копия. Переименование прежнего файла не заменяет документ')
                    require(all(content != item[-1] for item in pending), 'Повторяющийся файл замены')
                    targets.remove(old_id)
            else:
                require(prior and doc.get('id') == old_id, 'Добавьте файл документа')
                require(old_id not in targets, 'Замените отмеченный документ: ' + kind)
                filename, content = prior['filename'], prior['content']
                require(content and filename, 'Не удалось прочитать прежний документ')
            pending.append((index, kind, number, filename, content))

        collect(form.get('certificate'), None, 'Свидетельство')
        for index, person in enumerate(people):
            owner = person.get('id') or None
            if owner:
                require(prev and owner not in seen and self.one(
                    'SELECT id FROM person WHERE id=? AND rev=? AND participant=?',
                    owner, prev['id'], index == 0), 'Проверьте принадлежность документов')
                seen.add(owner)
            collect(person.get('identity'), index, 'Удостоверение', owner)
            if index:
                collect(person.get('family'), index, 'Документ члена семьи', owner)
            extras = person.get('extras', [])
            require(isinstance(extras, list), 'Проверьте список дополнительных документов')
            for d in old_docs.values():
                if owner and d['holder'] == owner and d['kind'] == 'Дополнительный документ':
                    replacement = next((x for x in extras if x.get('id') == d['id']), d)
                    collect(replacement, index, d['kind'], owner, d)
            for doc in extras:
                if doc.get('id'):
                    old = old_docs.get(doc['id'])
                    require(old and old['holder'] == owner and old['kind'] == 'Дополнительный документ')
                else:
                    collect(doc, index, 'Дополнительный документ', owner)
        require(not targets, 'Нужны замены всех отмеченных документов исходных владельцев')
        for content in additions:
            require(sum(item[-1] == content for item in pending) == 1,
                    'Новый документ не должен повторять другую копию')
        if prev:
            self.check_reply(prev, form, reply, changed)
        rev = self.insert('INSERT INTO revision(app,num,arrival,preparedOn,address,reply) VALUES (?,?,?,?,?,?)',
                          app, prev['num'] + 1 if prev else 1, form['arrival'], form['preparedOn'], clean(form['address']), reply)
        holders = {None: None}
        for index, person in enumerate(people):
            holders[index] = self.insert('INSERT INTO person(rev,name,birth,applicant,participant) VALUES (?,?,?,?,?)',
                                         rev, clean(person['name']), person['birth'], index == form['applicant'], index == 0)
        for index, kind, number, filename, content in pending:
            self.insert('INSERT INTO document(rev,holder,kind,number,filename,content) VALUES (?,?,?,?,?,?)',
                        rev, holders[index], kind, number, filename, content)
        details = f'Ответ на запрос № {reply}' if reply else 'Комплект принят'
        if prev and 'preparedOn' in changed:
            old_date = prev['preparedOn'] or 'не указана'
            details += f" · Дата готовности: {old_date} → {form['preparedOn']}"
        self.event(rev, REVIEW, details)

    def event(self, rev, status, details):
        self.insert('INSERT INTO event(rev,actor,status,details,created) VALUES (?,?,?,?,?)',
                    rev, self.user['phone'], status, details, now())

    def case(self, app):
        case = self.one('SELECT * FROM application WHERE id=?', app)
        require(case and (self.user['officer'] or case['owner'] == self.user['phone']))
        return case

    def _request_correction(self, rid, status, data):
        """Для правки анкеты или дополнения список замен может быть пустым."""
        actor = self.user['phone']
        reason = clean(data['note'])
        selected = data.get('targets', [])
        codes = data.get('requirements', [])
        require(isinstance(selected, list) and all(type(i) is int for i in selected),
                'Проверьте документы для замены')
        options = self.options(rid)
        allowed = set(options['fields']) | set(options['extras'])
        require(isinstance(codes, list) and all(isinstance(c, str) and c in allowed for c in codes)
                and len(codes) == len(set(codes)), 'Проверьте пункты запроса')
        require(selected or codes, 'Выберите поле анкеты, дополнительный документ или замену копии')
        available = {d['id'] for d in self.rows('SELECT id FROM document WHERE rev=?', rid)}
        require(set(selected) <= available and len(set(selected)) == len(selected), 'Проверьте список документов')
        if status == WAIT:
            require(data.get('present') is True, 'Подтвердите явку')
            self.insert('INSERT INTO visit(rev,officer,matches,note,created) VALUES (?,?,0,?,?)',
                        rid, actor, reason, now())
        request = self.insert('INSERT INTO correction(rev,reason,officer) VALUES (?,?,?)', rid, reason, actor)
        self.db.executemany('INSERT INTO correction_target(request,doc) VALUES (?,?)',
                            [(request, doc) for doc in selected])
        self.db.executemany('INSERT INTO correction_requirement(request,code) VALUES (?,?)',
                            [(request, code) for code in codes])
        self.event(rid, FIX, f'Запрос № {request} · {reason}')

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
            require(data.get('verified') is True, 'Сверьте состав семьи со свидетельством')
            self.event(rid, WAIT, 'Явитесь с оригиналами · ' + clean(data['note']))
        elif action == 'correct':
            require(officer and status in (REVIEW, WAIT))
            self._request_correction(rid, status, data)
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
            if rev['request']:
                request = rev['request']
                request['targets'] = self.targets(request['id'])
                request['requirements'] = self.requirements(request['id'])
                options = self.options(rid)
                labels = {**options['fields'], **options['extras']}
                request['labels'] = [labels[code] for code in request['requirements']]
        if self.user['officer'] and case['status'] in (REVIEW, WAIT):
            case['options'] = self.options(case['revisions'][0]['id'])
        return case

    def state(self):
        cases = []
        if self.user:
            ids = self.rows('SELECT id FROM application WHERE owner=? OR ?=1 ORDER BY id DESC',
                            self.user['phone'], self.user['officer'])
            cases = [self.detail(row['id']) for row in ids]
        return dict(user=self.user, cases=[c for c in cases if c['status'] != DONE],
                    archive=[c for c in cases if c['status'] == DONE], today=now()[:10])

    def download(self, doc):
        require(self.user)
        row = self.one('''SELECT d.content,d.filename,r.app FROM document d
                          JOIN revision r ON d.rev=r.id WHERE d.id=?''', doc)
        require(row)
        self.case(row['app'])
        return row
