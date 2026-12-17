# Лабораторная работа № 5. Диаграмма классов приложения

**Stake　/　ПИС　/　Вариант № 8**　 ·　Постановка на учёт по программе переселения

[ЛР 1](use_case.md) · [ЛР 2](er.md) · [ЛР 3](system_sequence.md) · [ЛР 4](class_sequence.md) · **ЛР 5**

> Как приложение проводит семейное обращение через проверку, возврат, очный приём и выдачу результата?

```mermaid
classDiagram
    direction TB
    class ServiceController {
        +login(phone, code)
        +signUp(phone, code)
        +checklist(form)
        +submit(form)
        +queue()
        +review(id, version, decision)
        +resubmit(id, version, reply)
        +complete(id, version, check)
        +history()
        +result(id)
    }
    class AuthService {
        +signUp(phone, code) Account
        +login(phone, code) Account
    }
    class AccountRepository {
        +findByPhone(phone) Account
        +insert(account)
    }
    class Account {
        -int id
        -String phone
        -String role
        +isOfficer() bool
    }
    class RegistrationService {
        +checklist(actor, form)
        +submit(actor, form)
        +queue(actor)
        +review(actor, id, version, decision)
        +resubmit(actor, id, version, reply)
        +complete(actor, id, version, check)
        +history(actor)
        +result(actor, id)
    }
    class PackagePolicy {
        +requiredDocuments(people)
        +deadlines(arrivalDate)
        +validate(form)
    }
    class ApplicationRepository {
        +insert(application)
        +load(id) Application
        +save(application, version)
        +byOwner(ownerId)
        +pending()
    }
    class Application {
        -int id
        -int ownerId
        -DateTime createdAt
        -int lockVersion
        +submit(actor, revision)
        +resubmit(actor, revision, requestId)
        +currentStatus() String
        +invite(actor, office)
        +canComplete(actor, version) bool
        +recordVisit(actor, check) Visit
        +requestCorrection(actor, reason) Correction
        +register(actor, visit) Registration
        +resultFor(actor)
    }
    class Revision {
        -int id
        -int number
        -Date arrivalDate
        -String residence
        -DateTime submittedAt
        +applicant() Person
        +members()
    }
    class Person {
        -String fullName
        -Date birthDate
        -String familyRole
        -bool isApplicant
    }
    class Document {
        -String kind
        -String number
        -Bytes content
    }
    class Correction {
        -int id
        -int officerId
        -String reason
        -DateTime requestedAt
    }
    class Visit {
        -int officerId
        -DateTime verifiedAt
        -bool matches
        -String note
    }
    class Registration {
        -String number
        -Date registeredOn
        -int officerId
    }
    class StatusEvent {
        -int actorId
        -String status
        -DateTime occurredAt
        -String details
    }
    ServiceController ..> AuthService
    ServiceController ..> RegistrationService
    AuthService ..> AccountRepository
    AccountRepository ..> Account
    RegistrationService ..> PackagePolicy
    RegistrationService ..> ApplicationRepository
    RegistrationService ..> Application
    ApplicationRepository ..> Application
    Application "0..*" --> "1" Account : owner
    Application "1" *-- "1..*" Revision
    Revision "1" *-- "1..*" Person
    Revision "1" *-- "1..*" Document
    Document "0..*" --> "0..1" Person : holder
    Revision "1" *-- "1..*" StatusEvent
    Revision "1" *-- "0..1" Correction : receives
    Revision "0..1" --> "0..1" Correction : answers
    Revision "1" *-- "0..1" Visit
    Application "1" *-- "0..1" Registration
    Registration "0..1" --> "1" Visit : basedOn
```

## 1. Как читать модель

Верхняя часть показывает входные операции и сервисы. В центре находится Application, управляющий состоянием обращения. Снизу представлены его версии и факты рассмотрения. Знак **+** обозначает открытый метод, **−** обозначает закрытое поле. Пунктир показывает использование класса, закрашенный ромб связывает целое с принадлежащими ему частями.

На схеме приведены значимые для поведения поля. Технические ключи и ограничения хранения раскрыты в [ЛР 2](er.md). Параметры form, reply, decision и check обозначают входные наборы данных. Они не требуют самостоятельных таблиц.

## 2. Распределение ответственности

| Класс | За что отвечает | Пример решения |
|---|---|---|
| ServiceController | Получает сведения из формы и определяет пользователя по сеансу | Добавляет actor к вызову сервиса. Поле роли из формы игнорируется |
| AuthService | Проверяет учебный код 123456 и нормализует телефон | При самостоятельной регистрации назначает роль заявителя. При входе читает существующую роль |
| AccountRepository и Account | Сохраняют уникальную запись и предоставляют проверку роли | Повторный номер не создаёт вторую запись. Сотрудник определяется через isOfficer |
| RegistrationService | Соединяет проверку доступа, предметную операцию и сохранение | Выбирает между приглашением и возвратом, запрашивает историю владельца |
| PackagePolicy | Строит перечень, вычисляет сроки и проверяет комплект | Для Анны и Ильи требует общее свидетельство и вложения отдельно по каждому человеку |
| ApplicationRepository | Загружает дело с версиями и сохраняет изменения в транзакции | Проверяет lockVersion при записи и сообщает о конфликте |
| Application | Разрешает переходы и сохраняет историю действий | Не позволяет завершить дело до положительной очной сверки |
| Revision, Person, Document | Описывают предъявленный комплект в конкретный момент | members возвращает всех включённых лиц, applicant выбирает одного подателя |
| Correction и StatusEvent | Связывают замечание с версией и сохраняют порядок действий | Запрос № 17 относится к версии 1, версия 2 содержит ответ |
| Visit и Registration | Разделяют факт сверки и окончательную выдачу | Неуспешный визит сохраняется без результата |

## 3. Операции от первого входа до выдачи

### 3.1. Регистрация и подготовка

Контроллер передаёт телефон и код в AuthService. При регистрации сервис проверяет уникальность через findByPhone и сохраняет аккаунт через insert. При входе неверный код не открывает сеанс. Служебные аккаунты создаются заранее.

Метод checklist вызывает requiredDocuments и deadlines. Для каждой позиции списка указывается владелец, кроме общего свидетельства. В учебной реализации сроки вычисляются по календарю рабочих дней от даты прибытия. Для расчёта принято начинать отсчёт со следующего дня и брать пятый и десятый рабочие дни. Это допущение для приложения. Само задание задаёт интервалы, без алгоритма включения первого дня.

### 3.2. Первая отправка и ответ на замечание

При первой подаче submit сервиса вызывает validate, создаёт экземпляр Application и первую Revision. Затем у созданного объекта вызывается submit(actor, revision). Репозиторий выполняет insert и возвращает присвоенный номер. У клиента до этого момента нет идентификатора обращения.

При исправлении resubmit загружает существующее дело, проверяет владельца, сверяет номер открытого запроса и заново проверяет весь комплект. Метод Application.resubmit добавляет версию и событие «На проверке». Старые вложения остаются доступны в истории проверки. Перезапись закрытого ответа запрещена.

### 3.3. Рассмотрение и личный приём

Сервис queue разрешает сотруднику читать очередь pending. Метод review получает решение с названием подразделения либо обоснованием возврата. В первом случае Application.invite записывает приглашение. Во втором requestCorrection открывает запрос. После каждого принятого решения вызывается save.

| Вызов из [ЛР 4](class_sequence.md) | Получатель | Условие или эффект |
|---|---|---|
| complete(actor, id, version, check) | RegistrationService | Организует сверку и возвращает подтверждённый исход |
| load(id) | ApplicationRepository | Читает последнее сохранённое состояние |
| canComplete(actor, version) | Application | Проверяет полномочия, состояние и актуальность данных |
| recordVisit(actor, check) | Application | Добавляет Visit к последней версии |
| register(actor, visit) | Application | При совпадении создаёт Registration и завершающее событие |
| requestCorrection(actor, reason) | Application | При расхождении создаёт Correction и событие возврата |
| save(application, version) | ApplicationRepository | Фиксирует все изменения вместе или отменяет их |

### 3.4. Получение результата

Метод history выбирает обращения через byOwner и собирает события всех версий каждого дела. Список оказанных услуг содержит только обращения с результатом. Открытие карточки вызывает result(actor, id), затем load и resultFor. Последний метод проверяет владельца и наличие регистрации. Из связанного визита выбирается проверенная версия и её список лиц. В кабинет передаются номер, дата и ФИО зарегистрированных людей. Копии личных документов в карточку результата не включаются.

## 4. Допустимые изменения состояния

| До операции | Кто действует | Метод объекта Application | После операции |
|---|---|---|---|
| Новое обращение | Заявитель | submit | На проверке |
| На проверке | Сотрудник | requestCorrection | Требуются исправления |
| Требуются исправления | Владелец | resubmit | На проверке |
| На проверке | Сотрудник | invite | Ожидает явки |
| Ожидает явки | Сотрудник | recordVisit и requestCorrection | Требуются исправления |
| Ожидает явки | Сотрудник | recordVisit и register | Поставлены на учёт |

Метод currentStatus берёт последнее событие. После завершения доступно чтение. Попытка повторно выдать результат блокируется в Application, а уникальный ключ обращения в REGISTRATION дополнительно защищает базу данных.

## 5. Контрольные примеры

| Входные условия | Ожидаемое поведение |
|---|---|
| В свидетельстве указан только участник | Проверка не требует документов родственников |
| Заявление подаёт член семьи | Заявитель и участник программы определяются разными признаками |
| У пользователя другой номер аккаунта | resultFor не выдаёт чужую карточку |
| На запрос № 17 уже ответили | Повторная отправка с тем же номером запроса не создаёт версию 3 |
| Два сотрудника одновременно завершили проверку | Первая транзакция фиксирует результат, вторая получает конфликт версии |

---

[Дорожная карта, раздел 8](https://github.com/ekabardinsky/pis_2026_10/blob/master/domains.md)　 ·　[Требования курса](https://github.com/ekabardinsky/pis_2026_10)　 ·　[ЛР 1](use_case.md) · [ЛР 2](er.md) · [ЛР 3](system_sequence.md) · [ЛР 4](class_sequence.md) · **ЛР 5**
