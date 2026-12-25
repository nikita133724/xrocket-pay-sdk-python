# Security Policy / Безопасность

## Supported release / Поддерживаемая версия

Use the latest published SDK release; the current audited release is 0.4.0. This independent SDK does not hold user balances, operate a merchant's business ledger or automatically execute financial actions. See [production integration guide](docs/production.md) and [verification report](docs/test_report.md).

Используйте актуальный опубликованный релиз; на момент этой проверки это 0.4.0. SDK не хранит клиентские балансы, не ведёт учёт заказов и не выполняет финансовые операции автоматически.

## Report a security issue privately / Сообщить о проблеме безопасности

Please use [GitHub private vulnerability reporting](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new) for suspected vulnerabilities in the SDK. Do not post exploit details, live credentials, reusable payment links, identifiers of real customers, or private transaction records in public issues. Use a minimal synthetic reproduction or testnet demonstration, report the SDK version and expected vs observed behavior.

Для сообщения об уязвимости воспользуйтесь [закрытой формой GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new). Не публикуйте рабочие токены, адреса с персональными данными, ссылки на реальные оплаты и приватные логи. Передайте версию SDK, безопасный синтетический пример или воспроизведение в тестовой сети.

Do not test another person's accounts or production funds. Security scanning and tests reduce risk but do not guarantee that software is free of defects.
