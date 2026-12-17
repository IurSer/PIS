# Вариант 8. Данные заявления и учёта

```mermaid
erDiagram
    ACCOUNT ||--o{ REQUEST : submits
    REQUEST ||--|{ PERSON : lists
    REQUEST ||--|{ DOCUMENT : contains
    PERSON o|--o{ DOCUMENT : identifies
    REQUEST ||--|{ EVENT : records
    ACCOUNT ||--o{ EVENT : performs
    REQUEST ||--o| RESULT : produces
    RESULT o|--|{ PERSON : covers
    ACCOUNT {
        int id PK
        string phone UK
        string role
    }
    REQUEST {
        int id PK
        int applicantId FK
        string certificateNumber
        date arrivalDate
        string residence
        datetime visitConfirmedAt
    }
    PERSON {
        int id PK
        int requestId FK
        int resultId FK
        string fullName
        date birthDate
        string familyRole
        boolean isApplicant
    }
    DOCUMENT {
        int id PK
        int requestId FK
        int personId FK
        string kind
        string number
        blob content
    }
    EVENT {
        int id PK
        int requestId FK
        int actorId FK
        datetime createdAt
        string status
        string comment
    }
    RESULT {
        int id PK
        int requestId FK, UK
        string registrationNumber UK
        date registeredOn
    }
```

У одного аккаунта может быть несколько обращений. Сотрудник не подаёт их за заявителя, его действия связаны с обращением через события. Храним только отправленные обращения. При первой отправке обязательны хотя бы один человек, документы и первое событие.

PERSON хранит состав конкретного заявления. Ровно одна запись обозначает участника программы, остальные относятся к членам семьи из свидетельства. Признак isApplicant отмечает одного из них независимо от семейной роли. ФИО не уникально, поэтому каждому присвоен отдельный ключ.

Свидетельство относится ко всему заявлению, поэтому personId для него пуст. Удостоверения личности и индивидуальные документы ссылаются на лицо из того же заявления. Номер свидетельства в REQUEST должен совпадать с номером приложенного свидетельства.

События упорядочены по времени и id. Последнее определяет текущий статус, комментарий объясняет возврат. Дата прибытия нужна для обоих сроков, visitConfirmedAt заполняется после очной проверки.

До завершения resultId пуст. Уникальность requestId в RESULT исключает повторную выдачу. При оформлении все лица этого заявления связываются с одним результатом в общей транзакции. Завершённые обращения образуют историю оказанных услуг.
