"""Веб-приложение «Переезд». Локальный сервер для постановки на учёт по программе переселения."""
import json
import os
import sqlite3
import webbrowser
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from domain import OFFICER, deadlines, require
from services import Service

ROOT = Path(__file__).resolve().parent
DB = os.getenv('STAKE_DB', str(ROOT / 'stake.db'))
HOST = '127.0.0.1:8080'


def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def init():
    with closing(connect()) as db, db:
        db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        if 'preparedOn' not in {row['name'] for row in db.execute('PRAGMA table_info(revision)')}:
            db.execute('ALTER TABLE revision ADD COLUMN preparedOn TEXT')
        db.execute('INSERT OR IGNORE INTO account VALUES (?,1)', (OFFICER,))


class Handler(BaseHTTPRequestHandler):
    def send(self, content, mime='application/json', status=200, headers=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def serve(self):
        try:
            require(self.headers.get('Host') == HOST)
            files = {'/Manrope_400Regular.ttf': ('Manrope_400Regular.ttf', 'font/ttf'),
                     '/Manrope_700Bold.ttf': ('Manrope_700Bold.ttf', 'font/ttf'),
                     '/valley.svg': ('valley.svg', 'image/svg+xml'),
                     '/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                     '/style.css': ('style.css', 'text/css')}
            if self.path in files:
                name, mime = files[self.path]
                return self.send((ROOT / 'static' / name).read_bytes(), mime + '; charset=utf-8')
            cookie = SimpleCookie(self.headers.get('Cookie', ''))
            token = cookie['sid'].value if 'sid' in cookie else ''
            headers = {}
            with closing(connect()) as db, db:
                if self.command == 'POST':
                    require(self.headers.get('Origin') == 'http://' + HOST)
                    size = int(self.headers.get('Content-Length', '0'))
                    require(0 < size <= 32 * 1024**2, 'Объём запроса превышает 32 МБ')
                    data = json.loads(self.rfile.read(size))
                    db.execute('BEGIN IMMEDIATE')
                else:
                    db.execute('BEGIN')
                api = Service(db, token)
                if self.command == 'GET' and self.path.startswith('/file/'):
                    doc = api.download(int(self.path[6:]))
                    return self.send(doc['content'], 'application/octet-stream',
                                     headers={'Content-Disposition': "attachment; filename*=UTF-8''" + quote(doc['filename'])})
                if self.path == '/state':
                    result = api.state()
                else:
                    require(self.command == 'POST')
                    action = self.path[1:]
                    result = {}
                    if action in ('signup', 'login', 'logout'):
                        if action == 'logout':
                            db.execute('DELETE FROM session WHERE token=?', (token,))
                            token = ''
                        else:
                            token = api.login(data, action == 'signup')
                        headers['Set-Cookie'] = f'sid={token}; HttpOnly; SameSite=Strict; Path=/'
                    elif action == 'dates':
                        result = deadlines(data['arrival'])
                    else:
                        result = {'id': api.change(action, data)}
            self.send(json.dumps(result).encode(), headers=headers)
        except (ValueError, KeyError, TypeError, AttributeError, sqlite3.Error) as exc:
            message = str(exc) if isinstance(exc, ValueError) and str(exc)[:1].isupper() else 'Проверьте данные и повторите попытку'
            self.send(json.dumps({'error': message}).encode(), status=400)

    do_GET = serve
    do_POST = serve


if __name__ == '__main__':
    init()
    server = ThreadingHTTPServer(('127.0.0.1', 8080), Handler)
    print('http://' + HOST)
    if not os.getenv('STAKE_DB'):
        webbrowser.open('http://' + HOST)
    server.serve_forever()
