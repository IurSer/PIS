"""Правила раздела 8 учебной дорожной карты."""
import base64
import re
from datetime import datetime, timedelta, timezone, date

OFFICER = '70000000001'
REVIEW, FIX, WAIT, DONE = 'На проверке', 'Требуются исправления', 'Ожидает явки', 'Поставлены на учёт'


def now():
    return datetime.now(timezone(timedelta(hours=5))).strftime('%Y-%m-%d %H:%M:%S')


def require(condition, message='Операция недоступна'):
    if not condition:
        raise ValueError(message)


def clean(value, size=240):
    require(isinstance(value, str) and 0 < len(value.strip()) <= size, 'Проверьте заполнение полей')
    return value.strip()


def phone_number(value):
    phone = re.sub(r'[ ()+\-]', '', clean(value))
    require(re.fullmatch('[78][0-9]{10}', phone), 'Введите номер из 11 цифр с 7 или 8')
    return '7' + phone[1:]


# Пятидневная неделя РФ. Постановления Правительства № 1335, 1466, 1187.
DAYS_OFF = {
    2025: {502, 508, 613, 1103, 1231},
    2026: {109, 309, 511, 1231},
    2027: {222, 503, 510, 614, 1105, 1231},
}
WORK_SAT = {(2025, 1101), (2027, 220)}


def working(day):
    code = day.month * 100 + day.day
    if (day.year, code) in WORK_SAT:
        return True
    holiday = code <= 108 or code in {223, 308, 501, 509, 612, 1104}
    return day.weekday() < 5 and not holiday and code not in DAYS_OFF.get(day.year, set())


def deadlines(arrival):
    day = date.fromisoformat(arrival)
    require(date(1900, 1, 1) <= day <= date.fromisoformat(now()[:10]), 'Проверьте дату прибытия')
    days = []
    while len(days) < 10:
        day += timedelta(days=1)
        if working(day):
            days.append(day.isoformat())
    return [days[4], days[9]]


def validate(form):
    deadlines(form['arrival'])
    ready = form.get('preparedOn')
    require(isinstance(ready, str) and len(ready) == 10, 'Укажите дату готовности комплекта')
    require(date.fromisoformat(form['arrival']) <= date.fromisoformat(ready) <= date.fromisoformat(now()[:10]),
            'Дата готовности должна быть между датой прибытия и сегодняшним днём включительно')
    clean(form['address'])
    people = form['people']
    require(isinstance(people, list) and len(people) > 0, 'Укажите участника')
    require(type(form['applicant']) is int and 0 <= form['applicant'] < len(people), 'Укажите заявителя')
    for person in people:
        clean(person['name'])
        require('1900-01-01' <= date.fromisoformat(person['birth']).isoformat() <= now()[:10],
                'Проверьте дату рождения')
    return people


def decode_file(doc):
    name = clean(doc['filename'], 180)
    data = base64.b64decode(doc['data'], validate=True)
    require(0 < len(data) <= 2 * 1024 * 1024, 'Файл должен быть от 1 байта до 2 МБ')
    valid = {'.pdf': b'%PDF-', '.png': b'\x89PNG\r\n\x1a\n', '.jpg': b'\xff\xd8', '.jpeg': b'\xff\xd8'}
    require(any(name.lower().endswith(ext) and data.startswith(sig) for ext, sig in valid.items()),
            'Поддерживаются PDF, PNG и JPEG')
    return name, data
