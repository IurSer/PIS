# Вариант 8. Классы приложения

```mermaid
classDiagram
    class Account {
        +int id
        +String phone
        +String role
    }
    class AuthService {
        +register(phone, code) Account
        +login(phone, code) Account
    }
    class ServiceController {
        +submit(form)
        +review(id, decision)
        +complete(id, check)
        +history()
        +result(id)
    }
    class RegistrationService {
        +submit(actor, form)
        +review(actor, id, decision)
        +complete(actor, id, check)
        +history(actor)
        +result(actor, id)
    }
    class RequestRepository {
        +load(id) Request
        +save(request)
        +listByApplicant(accountId)
    }
    class Request {
        +int id
        +String certificateNumber
        +Date arrivalDate
        +String residence
        +DateTime visitConfirmedAt
        +validatePackage()
        +submit(actor)
        +currentStatus() String
        +requestCorrection(actor, comment)
        +invite(actor)
        +canComplete(actor) bool
        +register(actor, check) Result
    }
    class Person {
        +String fullName
        +Date birthDate
        +String familyRole
        +bool isApplicant
    }
    class Document {
        +String kind
        +String number
        +Bytes content
    }
    class StatusEvent {
        +DateTime createdAt
        +String status
        +String comment
    }
    class Result {
        +String registrationNumber
        +Date registeredOn
    }
    AuthService ..> Account
    ServiceController ..> AuthService
    ServiceController ..> RegistrationService
    RegistrationService ..> RequestRepository
    RegistrationService ..> Request
    RequestRepository ..> Request
    Account "1" --> "0..*" Request : submits
    Request "1" *-- "1..*" Person
    Request "1" *-- "1..*" Document
    Document "0..*" --> "0..1" Person
    Request "1" *-- "1..*" StatusEvent
    StatusEvent "0..*" --> "1" Account : author
    Request "1" *-- "0..1" Result
    Result "0..1" --> "1..*" Person : covers
```

AuthService проверяет телефон и учебный SMS-код 123456. Самостоятельная регистрация создаёт заявителя. Учётная запись сотрудника создаётся заранее, выбрать эту роль при регистрации нельзя.

ServiceController принимает действия пользователя и передаёт удостоверенную личность в RegistrationService. Сервис ограничивает доступ заявителя собственными обращениями. Для истории он запрашивает listByApplicant, для выдачи результата проверяет владельца и завершение регистрации.

Request проверяет наличие свидетельства, участника, сведений об указанных членах семьи и документов каждого лица. Общий документ не привязан к одному человеку. При submit появляется событие «На проверке». Метод review сервиса вызывает invite при полном комплекте либо requestCorrection с пояснением. Исправленный комплект повторно проходит submit в том же заявлении.

Метод currentStatus читает последнее событие. Метод canComplete проверяет роль сотрудника и статус «Ожидает явки». После очной сверки register записывает время явки, создаёт Result для всех лиц из свидетельства и добавляет событие «Поставлены на учёт». При расхождениях сервис вызывает requestCorrection без выдачи результата.

RequestRepository загружает заявление вместе с зависимыми объектами и сохраняет их одной транзакцией. Композиция означает, что сведения о лицах, документы, события и результат принадлежат конкретному обращению. Аккаунт существует независимо от него.
