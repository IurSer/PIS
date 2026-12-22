"""Проверки на временной базе. Рабочая stake.db не затрагивается."""
import base64
import sqlite3
import unittest
from pathlib import Path

from domain import OFFICER, deadlines
from services import Service

ROOT = Path(__file__).parent


def file(name):
    content = (ROOT / 'samples' / (name + '.pdf')).read_bytes()
    return dict(number='08', filename=name + '.pdf', data=base64.b64encode(content).decode())


class TestService(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        self.db.execute('INSERT INTO account VALUES (?,1)', (OFFICER,))
        self.client = self.login('79000000008')
        self.staff = self.login(OFFICER)
        self.form = dict(address='Тюмень', arrival='2026-01-05', preparedOn='2026-01-06', certificate=file('family'),
                         applicant=0, people=[dict(name='Анна', birth='1991-04-04', identity=file('anna'))])
        self.client.change('submit', self.form)
        self.cmd = dict(id=1, version=0, note='Кабинет 8', targets=[2], verified=True, present=True, matches=True)
        self.db.commit()

    def login(self, phone):
        token = Service(self.db, '').login(dict(phone=phone, code='123456'), phone != OFFICER)
        return Service(self.db, token)

    def test_isolation(self):
        stranger = self.login('79000000009')
        self.assertEqual(stranger.state()['cases'], [])
        with self.assertRaises(ValueError):
            stranger.download(1)
        with self.assertRaises(ValueError):
            self.client.change('invite', self.cmd)
        self.assertTrue(self.staff.download(1)['content'].startswith(b'%PDF'))

    def test_auth(self):
        with self.assertRaises(ValueError):
            self.client.login(dict(phone=OFFICER, code='000000'), False)
        with self.assertRaises(ValueError):
            self.client.login(dict(phone=OFFICER, code='123456'), True)

    def test_registration(self):
        with self.assertRaises(ValueError):
            self.staff.change('register', self.cmd)
        self.staff.change('invite', self.cmd)
        with self.assertRaises(ValueError):
            self.staff.change('register', self.cmd)
        self.cmd['version'] = 1
        with self.assertRaises(ValueError):
            self.staff.change('register', dict(self.cmd, present=False))
        self.staff.change('register', self.cmd)
        with self.assertRaises(ValueError):
            self.staff.change('register', dict(self.cmd, version=2))
        self.assertEqual(len(self.client.rows('SELECT * FROM registration')), 1)

    def test_repeat_visit(self):
        self.staff.change('invite', self.cmd)
        self.staff.change('correct', dict(self.cmd, version=1, matches=False, note='Замените копию'))
        self.client.change('reply', self.correction_form(self.client.detail(1)))
        self.staff.change('invite', dict(self.cmd, version=3))
        self.staff.change('register', dict(self.cmd, version=4))
        case = self.client.detail(1)
        self.assertEqual(len(case['revisions']), 2)
        self.assertEqual(len(case['events']), 6)
        self.assertEqual(case['revisions'][0]['reply'], 1)

    def test_rollback(self):
        with self.assertRaises(ValueError), self.db:
            self.client.change('submit', dict(self.form, certificate={}))
        self.assertEqual(len(self.client.state()['cases']), 1)

    def correction_form(self, case):
        rev = case['revisions'][0]
        person = dict(rev['people'][0])
        person['identity'] = next(d for d in rev['docs'] if d['kind'] == 'Удостоверение')
        person['identity'] = dict(file('updated' if rev['num']==1 else 'anna'), id=person['identity']['id'])
        return dict(self.form, id=1, version=case['version'], reply=rev['request']['id'],
                    certificate=next(d for d in rev['docs'] if d['kind'] == 'Свидетельство'),
                    people=[person])

    def test_multiple_documents_survive_next_reply(self):
        self.staff.change('correct', self.cmd)
        reply = self.correction_form(self.client.detail(1))
        reply['people'][0]['extras'] = [file('extra'), file('relation')]
        self.client.change('reply', reply)
        self.staff.change('correct', dict(self.cmd, version=2, targets=[4]))
        self.client.change('reply', self.correction_form(self.client.detail(1)))
        current, previous, first = self.staff.detail(1)['revisions']
        self.assertEqual(len(first['docs']), 2)
        for rev in (current, previous):
            self.assertCountEqual([doc['filename'] for doc in rev['docs']],
                                  ['family.pdf', 'updated.pdf' if rev['num']==2 else 'anna.pdf', 'extra.pdf', 'relation.pdf'])
            for doc in rev['docs']:
                if doc['kind'] != 'Свидетельство':
                    self.assertEqual(doc['holder'], rev['people'][0]['id'])
                self.assertEqual(self.staff.download(doc['id'])['content'],
                                 (ROOT / 'samples' / doc['filename']).read_bytes())

    def test_empty_replacement_rolls_back(self):
        with self.db:
            self.staff.change('correct', self.cmd)
        reply = self.correction_form(self.client.detail(1))
        reply['people'][0]['identity']['data'] = ''
        with self.assertRaisesRegex(ValueError, '0 байт'), self.db:
            self.client.change('reply', reply)
        case = self.client.detail(1)
        self.assertEqual(len(case['revisions']), 1)
        self.assertEqual(case['status'], 'Требуются исправления')

    def test_empty_supplement(self):
        with self.db:
            self.staff.change('correct', self.cmd)
        reply = self.correction_form(self.client.detail(1))
        reply['people'][0]['extras'] = [dict(file('extra'), data='')]
        with self.assertRaisesRegex(ValueError, '0 байт'), self.db:
            self.client.change('reply', reply)
        self.assertEqual(len(self.client.detail(1)['revisions']), 1)

    def test_first_submission_date_is_stable(self):
        self.db.execute("UPDATE event SET created='2026-01-06 09:00:00'")
        self.staff.change('correct', self.cmd)
        self.client.change('reply', self.correction_form(self.client.detail(1)))
        self.staff.change('invite', dict(self.cmd, version=2))
        case = self.client.detail(1)
        self.assertEqual(case['submittedOn'], '2026-01-06')
        self.assertEqual(case['status'], 'Ожидает явки')
        self.assertLessEqual(case['submittedOn'], case['revisions'][0]['dates'][0])

    def open_request(self, *codes, targets=None):
        with self.db:
            self.staff.change('correct', dict(self.cmd, targets=targets or [],
                                              requirements=list(codes), note='Уточните данные'))
        case = self.client.detail(1)
        rev = case['revisions'][0]
        form = self.correction_form(case)
        form['people'][0]['identity'] = next(d for d in rev['docs'] if d['kind'] == 'Удостоверение')
        return form

    def reject_reply(self, form):
        with self.assertRaises(ValueError), self.db:
            self.client.change('reply', form)
        case = self.client.detail(1)
        self.assertEqual(len(case['revisions']), 1)
        self.assertEqual(case['status'], 'Требуются исправления')
        self.assertEqual(case['version'], 1)

    def test_date_only_preserves_history_and_files(self):
        form = self.open_request('preparedOn')
        self.reject_reply(form)
        self.reject_reply(dict(form, preparedOn='2025-12-01'))
        self.client.change('reply', dict(form, preparedOn='2026-01-07'))
        case = self.client.detail(1)
        new, old = case['revisions']
        self.assertEqual(old['request']['targets'], [])
        self.assertEqual((old['preparedOn'], new['preparedOn']), ('2026-01-06', '2026-01-07'))
        self.assertIn('2026-01-06 → 2026-01-07', case['events'][-1]['details'])
        for previous, current in zip(old['docs'], new['docs']):
            self.assertEqual(self.client.download(previous['id']), self.client.download(current['id']))

    def test_date_can_change_during_replacement(self):
        self.staff.change('correct', self.cmd)
        reply = self.correction_form(self.client.detail(1))
        self.client.change('reply', dict(reply, preparedOn='2026-01-09'))
        self.assertEqual(self.staff.detail(1)['revisions'][0]['preparedOn'], '2026-01-09')

    def test_only_requested_fields_count(self):
        form = self.open_request('address', 'name:1')
        self.reject_reply(dict(form, address='Новый адрес'))
        form['people'][0]['name'] = 'Анна Миронова'
        self.reject_reply(dict(form, address=' Тюмень '))
        self.client.change('reply', dict(form, address='Тюмень, ул. Учебная, 8'))
        latest = self.client.detail(1)['revisions'][0]
        self.assertEqual(latest['people'][0]['name'], 'Анна Миронова')
        self.assertEqual(len(latest['docs']), 2)

    def test_only_extra_document(self):
        form = self.open_request('extra:1')
        self.reject_reply(form)
        person = form['people'][0]
        person['extras'] = [dict(file('anna'), filename='renamed.pdf')]
        self.reject_reply(form)
        person['extras'] = [file('extra')]
        self.client.change('reply', form)
        new, old = self.staff.detail(1)['revisions']
        self.assertEqual(len(old['docs']), 2)
        self.assertCountEqual([doc['filename'] for doc in new['docs']],
                              ['anna.pdf', 'family.pdf', 'extra.pdf'])

    def test_combined_request_needs_every_item(self):
        form = self.open_request('extra:1', 'preparedOn', targets=[2])
        form['preparedOn'] = '2026-01-07'
        person = form['people'][0]
        person['extras'] = [file('extra')]
        self.reject_reply(form)
        person['identity'] = dict(file('updated'), id=2)
        person['extras'] = []
        self.reject_reply(form)
        person['extras'] = [file('extra')]
        self.client.change('reply', form)
        self.assertEqual(self.client.detail(1)['status'], 'На проверке')

    def test_unknown_or_malformed_requirements(self):
        for codes in [['extra:999'], ['phone'], ['address', 'address'], 'preparedOn', [None]]:
            with self.assertRaises(ValueError), self.db:
                self.staff.change('correct', dict(self.cmd, targets=[], requirements=codes))
        self.assertFalse(self.client.detail(1)['revisions'][0]['request'])

    def test_correction_after_visit_without_replacement(self):
        self.staff.change('invite', self.cmd)
        self.staff.change('correct', dict(self.cmd, version=1, targets=[], requirements=['number:1'],
                                          matches=False))
        case = self.client.detail(1)
        form = self.correction_form(case)
        form['people'][0]['identity'] = case['revisions'][0]['docs'][1]
        form['certificate']['number'] = 'С-009'
        self.client.change('reply', form)
        self.staff.change('invite', dict(self.cmd, version=3))
        self.staff.change('register', dict(self.cmd, version=4))
        self.assertEqual(self.staff.detail(1)['status'], 'Поставлены на учёт')

    def test_separate_dates(self):
        self.db.execute("UPDATE event SET created='2026-01-19 09:00:00'")
        self.staff.change('correct', self.cmd)
        self.client.change('reply', self.correction_form(self.client.detail(1)))
        case = self.client.detail(1)
        for rev in case['revisions']:
            self.assertEqual(rev['preparedOn'], '2026-01-06')
            self.assertLess(rev['preparedOn'], rev['dates'][0])
            self.assertGreater(case['submittedOn'], rev['dates'][0])

    def test_invalid_preparation_dates(self):
        from domain import validate
        for day in [None, '', '2026-01-04', '2999-01-01', '2026-02-31']:
            with self.assertRaises(ValueError):
                validate(dict(self.form, preparedOn=day))

    def test_request_scope(self):
        for ids in [[], [999], [2,2]]:
            with self.assertRaises(ValueError), self.db:
                self.staff.change('correct', dict(self.cmd, targets=ids))
        with self.assertRaises(ValueError), self.db:
            self.staff.change('invite', dict(self.cmd, verified=False))

    def test_no_false_reply(self):
        with self.db:
            self.staff.change('correct', self.cmd)
        for doc in [dict(id=2,number='08'),dict(file('anna'),id=2,filename='new.pdf'),
                    dict(file('updated'),id=1),None]:
            reply = self.correction_form(self.client.detail(1))
            reply['people'][0].update(identity=doc, extras=[file('extra')])
            with self.assertRaises(ValueError), self.db:
                self.client.change('reply', reply)
            self.assertEqual(len(self.client.detail(1)['revisions']),1)
            self.assertEqual(self.client.detail(1)['status'],'Требуются исправления')

    def test_multiple_targets(self):
        with self.db:
            self.staff.change('correct', dict(self.cmd,targets=[1,2]))
        reply = self.correction_form(self.client.detail(1))
        with self.assertRaises(ValueError), self.db:
            self.client.change('reply', reply)
        reply['certificate'] = dict(file('relation'),id=1)
        self.client.change('reply',reply)
        self.assertEqual(len(self.staff.detail(1)['revisions']),2)

    def test_archive(self):
        self.staff.change('invite',self.cmd)
        self.staff.change('register',dict(self.cmd,version=1))
        self.assertEqual(self.staff.state()['cases'],[])
        self.assertEqual(self.staff.state()['archive'][0]['id'],1)

    def test_removed_holder(self):
        child = dict(name='Илья',birth='2016-05-10',identity=file('child'),family=file('relation'))
        with self.db:
            self.client.change('submit',dict(self.form,people=self.form['people']+[child]))
            rev = self.client.detail(2)['revisions'][0]
            target = next(d['id'] for d in rev['docs'] if d['filename']=='child.pdf')
            self.staff.change('correct',dict(self.cmd,id=2,targets=[target]))
        reply = self.correction_form(self.client.detail(2))
        reply['id'] = 2
        reply['people'][0]['identity'] = next(d for d in rev['docs'] if d['filename']=='anna.pdf')
        with self.assertRaises(ValueError), self.db:
            self.client.change('reply',reply)
        self.assertEqual(len(self.client.detail(2)['revisions']),1)
        reply['people'].append(dict(child,id=rev['people'][1]['id'],identity=dict(file('updated'),id=target)))
        self.client.change('reply',reply)
        self.assertEqual(len(self.client.detail(2)['revisions']),2)

    def test_legacy_request(self):
        with self.db:
            self.staff.change('correct', self.cmd)
            self.db.execute('DELETE FROM correction_target')
            self.db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        reply = self.correction_form(self.client.detail(1))
        with self.assertRaises(ValueError), self.db:
            self.client.change('reply',reply)
        reply['certificate'] = dict(file('relation'),id=1)
        self.client.change('reply',reply)

    def test_restart_keeps_field_request_without_targets(self):
        reply = self.open_request('address')
        self.db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        request = self.client.detail(1)['revisions'][0]['request']
        self.assertEqual(request['targets'], [])
        self.client.change('reply', dict(reply, address='Другой адрес'))

    def test_supplement_cannot_double_as_replacement(self):
        form = self.open_request('extra:1', targets=[2])
        form['people'][0]['identity'] = dict(file('updated'), id=2)
        form['people'][0]['extras'] = [file('updated')]
        self.reject_reply(form)

    def test_extra_for_wrong_person(self):
        child = dict(name='Илья', birth='2016-05-10', identity=file('child'), family=file('relation'))
        with self.db:
            self.client.change('submit', dict(self.form, people=self.form['people'] + [child]))
            rev = self.client.detail(2)['revisions'][0]
            parent, son = rev['people']
            code = f"extra:{son['id']}"
            self.staff.change('correct', dict(self.cmd, id=2, targets=[], requirements=[code]))
        case = self.client.detail(2)
        reply = self.correction_form(case)
        reply['id'] = 2
        reply['people'][0].update(identity=rev['docs'][1], extras=[file('extra')])
        reply['people'].append(dict(son, identity=rev['docs'][2], family=rev['docs'][3]))
        with self.assertRaises(ValueError), self.db:
            self.client.change('reply', reply)
        reply['people'][1]['extras'] = reply['people'][0].pop('extras')
        self.client.change('reply', reply)
        latest = self.client.detail(2)['revisions'][0]
        extra = next(d for d in latest['docs'] if d['filename'] == 'extra.pdf')
        self.assertEqual(extra['holder'], latest['people'][1]['id'])

    def test_calendar(self):
        self.assertEqual(deadlines('2025-12-30'),['2026-01-16','2026-01-23'])
        self.assertEqual(deadlines('2026-05-04')[0],'2026-05-12')
        self.assertEqual(deadlines('2025-10-27')[0],'2025-11-01')

    def test_workdays(self):
        self.assertEqual(deadlines('2025-11-07'), ['2025-11-14', '2025-11-21'])


if __name__ == '__main__':
    unittest.main()
