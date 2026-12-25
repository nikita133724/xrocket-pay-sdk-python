# Security policy / Политика безопасности

[Русский](#русский) · [English](#english)

## Русский

### Поддерживаемая версия

Актуальный проверенный опубликованный релиз — [xrocket-pay-sdk 0.4.0](https://pypi.org/project/xrocket-pay-sdk/0.4.0/), Python 3.11+. Используйте свежую поддерживаемую версию, проверяйте изменения перед обновлением и фиксируйте версию своего приложения. Публикация текущего релиза имеет PyPI provenance. SDK независим от xRocket, не хранит клиентские балансы и не осуществляет финансовые действия самостоятельно. Тесты, аудит и происхождение пакета снижают риски, но не гарантируют отсутствие дефектов.

См. [production guide](docs/production.md), [webhook guide](docs/webhooks.md), [logging](docs/logging.md) и [отчёт о проверках](docs/test_report.md).

### Сообщить о проблеме безопасности

В публичном GitHub-репозитории включён механизм **закрытого сообщения об уязвимости**. Используйте [GitHub private vulnerability reporting](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new), чтобы сообщить о предполагаемом дефекте SDK приватно. Это подходящий канал для чувствительного отчёта, а не публичный Issues.

В приватном сообщении укажите:

- версию SDK, Python, окружение testnet/production и затронутый компонент;
- ожидаемое и наблюдаемое поведение;
- минимальный безопасный пример на синтетических данных или в собственном testnet;
- обезличенные метрики/журнал только в необходимом объёме.

Не отправляйте реальные ключи API, webhook secrets, бот-токены, сессионные данные, подписанные реальные тела запросов, ссылки оплаты/чеков, сведения о клиентах или приватные финансовые записи. Не публикуйте детали уязвимости, персональные данные и чувствительные отчёты в открытых Issues или комментариях. Проверяйте только собственные ресурсы; не тестируйте чужие аккаунты, не используйте реальные средства для повторения проблемы. Если подозреваете утечку ключа, отзовите/смените его у провайдера и проверьте операции своего приложения. Для проблем в самом сервисе xRocket, а не в SDK, обращайтесь через [официальную поддержку xRocket](https://docs.xrocket.exchange/support).

### Граница ответственности

Храните секреты на сервере приложения, отделяйте testnet от production, ограничивайте права, обработку webhook и данные логов. Приложение отвечает за авторизацию, политику уведомлений, свою БД, восстановление после рестарта, проверку назначения и подтверждение реальных операций. Не считайте принятую HTTP-операцию или подпись webhook автоматической выдачей услуги. Проверяйте состояние, ID и суммы нужного заказа. SDK не предоставляет автоматический механизм бизнес-восстановления или перемещения средств.

## English

### Supported release

The current audited published release is [xrocket-pay-sdk 0.4.0](https://pypi.org/project/xrocket-pay-sdk/0.4.0/) for Python 3.11+. Use a maintained release, review upgrade changes and pin the version tested for your application. PyPI records provenance for the current release. This SDK is independent of xRocket; it does not hold internal customer balances or execute financial actions autonomously. Tests, audits and package provenance reduce risks but do not guarantee defect-free software.

See the [production guide](docs/production.md), [webhook guide](docs/webhooks.md), [logging](docs/logging.md), and [verification report](docs/test_report.md).

### Report a security issue privately

**GitHub private vulnerability reporting is enabled** on the public repository. Use its [private vulnerability report form](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new) for suspected SDK security issues rather than a public issue.

Please provide in your private report:

- affected SDK and Python versions, testnet/production environment, and component;
- expected and observed behavior;
- a minimal safe synthetic example or a test involving only your own testnet app;
- only the necessary anonymized logs or metrics.

Do not share live API keys, webhook secrets, Telegram bot credentials, session material, signed real request bodies, reusable payment/claim links, customer information or private financial records. Do not publish sensitive vulnerability details or logs in public issues or comments. Restrict testing to resources you own and never use other people's accounts or production funds to reproduce a security issue. If a key may have leaked, revoke/rotate it with the provider and review your application's operations. Report issues with the xRocket service itself through [official xRocket support](https://docs.xrocket.exchange/support).

### Responsibility boundary

Keep keys server-side, separate testnet from production, and restrict access, webhook processing and diagnostic data. The integrating application owns authorization, notifications, persistent order storage, restart recovery, recipient verification and confirmed live financial actions. An accepted HTTP operation or authenticated webhook must not automatically grant a service: check the relevant state, IDs and amounts against the merchant's persisted order. The SDK supplies no automatic business-recovery or money-moving process.
