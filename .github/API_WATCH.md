# xRocket API contract monitor / Мониторинг API xRocket

Every day at 03:23 UTC (09:23 Omsk), GitHub Actions compares the public production and testnet OpenAPI documents with the reviewed fingerprint baseline. You may also run the workflow manually under Actions → xRocket API contract monitor → Run workflow.

Ежедневно в 03:23 UTC (09:23 Омск) GitHub Actions сравнивает открытые OpenAPI-спецификации production и testnet с контрольной версией. Также можно запустить проверку вручную: Actions → xRocket API contract monitor → Run workflow.

- The baseline stores only names and hashes of routes, operations, component schemas and property contracts. It ignores descriptions/summaries and irrelevant ordering of selected arrays; it does not fetch private records, access API credentials, perform financial requests, publish an SDK, or upload artifacts.
- Контрольная версия содержит только имена и хеши путей, операций, компонентов и свойств. Описания/краткие аннотации и порядок некоторых массивов не учитываются. Приватные данные, ключи, денежные запросы, публикация SDK и загрузка артефактов не используются.
- Changes create a public issue listing added, removed and changed contract entries. Identical drift is reported once, even if its issue is closed. Invalid or unavailable specifications fail the workflow instead of reporting a false removal. Documentation-only changes and undocumented server behavior are not guaranteed to be detected.
- Изменения создают публичный Issue со списком добавленных, удалённых и изменённых частей API. Повтор по тому же состоянию не создаётся даже при закрытом Issue. Недоступность или невалидный ответ приводит к ошибке проверки, а не ложному уведомлению об удалении методов. Изменения только в текстовой документации и недокументированном поведении сервера не гарантированно отслеживаются.

After reviewing drift and adapting the SDK if needed, a maintainer may explicitly refresh the baseline and commit the updated JSON:

После проверки изменений и при необходимости обновления SDK сопровождающий вручную обновляет контрольную версию и коммитит JSON:

```bash
python .github/scripts/xrocket_api_watch.py refresh-baseline
git diff -- .github/scripts/xrocket_api_baseline.json
```

Never refresh blindly. / Не обновляйте контрольную версию вслепую.

**GitHub limitation / Ограничение GitHub:** scheduled workflows in public repositories can be disabled after 60 days without repository activity. Re-enable the workflow in Actions if needed. Enable repository Watch → All Activity for issue notifications; GitHub notification preferences determine delivery.

GitHub может отключить расписание в публичном репозитории после 60 дней без активности. При необходимости включите workflow заново через Actions. Для оповещений об Issue включите Watch → All Activity; доставка зависит от настроек уведомлений GitHub.

[GitHub docs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)
