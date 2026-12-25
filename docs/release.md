# Release and installation / Релиз и установка

## Published version / Опубликованная версия

**SDK 0.4.1** is an independent MIT-licensed Python library for the xRocket **Current Pay API v1.0.0**, not an official product of xRocket. The version of the SDK is independent of the provider's API version.

**SDK 0.4.1** — независимая библиотека Python под лицензией MIT для xRocket **Current Pay API v1.0.0**, а не официальный продукт xRocket. Версия SDK не совпадает с версией API поставщика и изменяется независимо.

- [PyPI package / Пакет PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.1/)
- [GitHub release and tag / Релиз и тег GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.1)
- [CI Python 3.11–3.14](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801036726)
- [PyPI Trusted Publishing](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801339671)

Install the exact published version from the package index, check the installed package and open the offline command-line reference. The GitHub tag is an alternative source installation; it represents the same reviewed SDK release.

Установите именно опубликованную версию из индекса пакетов, проверьте установку и откройте локальный справочник командной строки. Альтернатива — установка из тега GitHub, соответствующего тому же проверенному выпуску SDK.

```bash
python -m pip install xrocket-pay-sdk==0.4.1
python -m pip check
python -m xrocket_pay --help
xrocket-pay --help

# Alternative source installation / Альтернативная установка из исходников
python -m pip install git+https://github.com/nikita133724/xrocket-pay-sdk-python.git@v0.4.1
```

A fresh installation directly from PyPI, installation from the GitHub tag and testing of the extracted published source archive were verified. The published source suite passed **1331 tests and 407 subtests**. The GitHub CI matrix passed Python 3.11, 3.12, 3.13 and 3.14. See [the full verification report](test_report.md) for precise coverage, dependency-audit and static-scan results and limitations.

Проверены установка в чистое окружение непосредственно из PyPI, установка из тега GitHub и прогон извлечённого опубликованного исходного архива. В опубликованных исходниках прошли **1331 тест и 407 подтестов**. Матрица GitHub CI прошла на Python 3.11, 3.12, 3.13 и 3.14. Точный объём проверок, результаты аудита зависимостей и статического анализа, а также их ограничения — в [полном отчёте](test_report.md).

The wheel provides the SDK, public types, API manifest and offline CLI. Test/release tools in the source repository are separate and optional; they do not participate in normal SDK operation. Testnet is the default environment; a production client must be selected explicitly. The SDK does not configure or operate any production merchant, and the CLI does not send requests or money.

Wheel включает SDK, публичные типы, манифест API и офлайн-CLI. Инструменты тестирования и выпуска в исходном репозитории отделены и необязательны, обычной работе SDK они не нужны. По умолчанию используется testnet; production выбирается явно. SDK не настраивает и не обслуживает боевое приложение продавца. CLI не выполняет запросы и денежные операции.

## Checklist for future versions / Чек-лист будущих версий

1. Review the current public xRocket Pay OpenAPI for production and testnet. Compare paths, required fields and supported response shapes. Keep Exchange and Legacy separate from Current Pay.
2. Run `python -m pytest -q` against the source. Run sandbox/live fixtures only when separately authorized for their concrete inputs and budget; keep their secrets and runtime artifacts out of any release. A passing test does not prove availability of every asset/network.
3. Install development tools and build:
   ```bash
   python -m pip install .[dev]
   python -m build --no-isolation
   python tools/check_release_archives.py dist
   ```
   Inspect the exact versioned artifacts, not the entire working directory.
4. Install the wheel in a fresh virtual environment outside the source tree. Check both CLI entry points, public imports, version, typed package and embedded manifest. Execute the CI matrix; report Python versions actually tested. Check resolved dependencies and inspect static-analysis results; do not claim absolute security.
5. Keep Project URLs pointing to the actual SDK repository, documentation and issue tracker. Clearly distinguish SDK documentation from xRocket's official API reference.
6. Review public docs, examples, ownership and licensing. Never publish API or webhook tokens, Telegram/bot credentials, personal IDs, transaction hashes, private wallet addresses, environment files, build backups or runtime fixtures.
7. Select the destination repository and package index explicitly. Once a version has been published, do not overwrite or replace it with a different build under the same version; bump the version and record the changes.

1. Сверьте актуальный публичный OpenAPI xRocket Pay для production и testnet: пути, обязательные поля, допустимые форматы ответа. Не смешивайте Current Pay с Exchange и Legacy.
2. Запустите `python -m pytest -q` на исходниках. Sandbox/live-проверки проводите только после отдельного согласования конкретных входных данных и бюджета. Секреты и рабочие артефакты исключайте из релиза. Успешный тест не доказывает доступность каждой пары актива и сети.
3. Установите средства разработки, соберите пакет и выполните проверку архивов командами, указанными выше. Проверяйте именно артефакты выбранной версии, а не весь рабочий каталог.
4. Установите wheel в чистое виртуальное окружение вне исходников. Проверьте обе точки входа CLI, публичные импорты, версию, типизацию и встроенный манифест. Запустите матрицу CI и укажите фактически проверенные версии Python. Проверьте разрешённые версии зависимостей и результаты статического анализа; не утверждайте, что безопасность абсолютна.
5. Указывайте фактические адреса репозитория SDK, документации и трекера проблем. Явно отделяйте документацию SDK от официального API-справочника xRocket.
6. Проверьте публичные документы, примеры, авторство и лицензии. Не публикуйте API/Webhook-токены, учётные данные Telegram и ботов, личные ID, хеши транзакций, приватные адреса кошельков, файлы окружения, резервные копии сборок и рабочие тестовые данные.
7. Явно выберите репозиторий и индекс публикации. Опубликованную версию не заменяйте другой сборкой с тем же номером; повысьте версию и опишите изменения.

## Maintainer-only PyPI publishing / Публикация PyPI для сопровождающего

The public GitHub repository includes a manually dispatched `.github/workflows/publish.yml`. It does not publish on every commit and has no long-lived PyPI token. The maintainers use PyPI Trusted Publishing with OIDC. A verified PyPI account with 2FA and the corresponding Trusted Publisher must be configured by the account owner. The following is configuration for the publisher, not a task users must perform to install the SDK.

В публичном репозитории GitHub есть workflow `.github/workflows/publish.yml`, который запускается вручную: публикации при каждом коммите нет, постоянный токен PyPI не используется. Сопровождающие работают через PyPI Trusted Publishing (OIDC). Владелец учётной записи должен настроить подтверждённый аккаунт PyPI с 2FA и соответствующего Trusted Publisher. Приведённые ниже параметры относятся к сопровождающему, а не к пользователю, устанавливающему SDK.

| Setting / Параметр | Value / Значение |
|---|---|
| PyPI project / Проект | `xrocket-pay-sdk` |
| GitHub owner / Владелец | `nikita133724` |
| Repository / Репозиторий | `xrocket-pay-sdk-python` |
| Workflow filename / Имя workflow | `publish.yml` |
| GitHub environment / Окружение | `pypi` |

For future releases, configure the GitHub environment with the maintainer's desired approval controls and main-branch restriction, bump the version in `pyproject.toml`, review the build and run the publishing workflow manually from main. The CI jobs test, build and check artifacts before the publish job. The matching version tag must point to the exact main commit. The workflow builds a single vetted artifact set, publishes it to PyPI, then attaches the identical files to the GitHub release. Publishing the source repository alone does not publish a package to PyPI. Use a separate TestPyPI project if needed; never embed an API token in workflow files.

Для следующих выпусков настройте в GitHub environment нужное согласование сопровождающими и ограничение веткой main, повысьте версию в `pyproject.toml`, проверьте сборку и вручную запустите workflow публикации из main. CI выполняет тесты, сборку и проверку артефактов до публикации. Тег версии должен указывать на точный коммит main. Workflow собирает один проверенный набор артефактов, публикует его в PyPI и прикрепляет те же файлы к GitHub Release. Публикация репозитория с исходниками сама по себе не публикует пакет в PyPI. При необходимости используйте отдельный проект TestPyPI; не встраивайте API-токены в workflow-файлы.

Official guides / Официальные инструкции:
- [PyPI Trusted Publishing configuration / Настройка Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
- [Using a Trusted Publisher / Использование Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
