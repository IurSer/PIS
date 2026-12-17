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
        self.form = dict(address='Тюмень', arrival='2026-01-05', certificate=file('family'),
                         applicant=0, people=[dict(name='Анна', birth='1991-04-04', identity=file('anna'))])
        self.client.change('submit', self.form)
        self.cmd = dict(id=1, version=0, note='Кабинет 8', present=True, matches=True)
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
        self.client.change('reply', dict(self.form, id=1, version=2, reply=1))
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

    def test_workdays(self):
        self.assertEqual(deadlines('2025-11-07'), ['2025-11-14', '2025-11-21'])


if __name__ == '__main__':
    unittest.main()
