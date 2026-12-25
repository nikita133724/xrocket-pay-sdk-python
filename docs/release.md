# Release checklist / Подготовка релиза

Before publishing an independent open-source version:

1. Review the current public xRocket Pay OpenAPI for production and testnet. Compare routes, required fields and supported response types. Do not mix the separate Exchange API with Current Pay.
2. Run `python -m pytest -q`; execute only explicitly authorized sandbox/live fixtures and keep their secrets and artifacts separate. Test behavior is not a guarantee of availability for every asset or network.
3. Build from the project with `python -m build --no-isolation` (install the dev extra first). Run `python tools/check_release_archives.py dist`. Review the exact versioned artifacts, not the entire working directory.
4. Install the wheel in a new virtual environment outside the source tree. Run `python -m xrocket_pay --help` and `xrocket-pay --help`; check imports, package metadata and embedded API manifest. Run the CI Python matrix and report which versions were actually executed.
5. In the final repository, set the Project URLs to the actual SDK repository, documentation and issue tracker. Keep xRocket vendor documentation separately identified; this is not an official product.
6. Review public docs, examples, ownership and licensing. Never include API tokens, webhook shared secrets, bot tokens, personal IDs, transaction hashes, private wallet addresses, environment files, build backups or runtime fixtures.
7. Publish only to a maintainers' explicitly selected repository and package index. Once a version has been published, do not overwrite or replace it with a different build under the same version; bump version and record changes.

The SDK does not configure or operate any production merchant. The command-line tool only documents available APIs offline. Testnet remains the default environment.

## PyPI / Установка через pip по имени

The GitHub repository contains a manually dispatched `.github/workflows/publish.yml` workflow. It does not publish on every commit and has no long-lived PyPI token. To publish, the project owner must register a verified PyPI account with 2FA and configure a [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/):

- PyPI project: `xrocket-pay-sdk`
- GitHub owner: `nikita133724`
- Repository: `xrocket-pay-sdk-python`
- Workflow filename: `publish.yml`
- GitHub environment: `pypi`

Confirm the project name remains available and configure the GitHub environment with the desired maintainer approval controls and main-branch restriction. Once ready, the owner explicitly runs the workflow from main with the exact version in pyproject.toml; CI tests, builds and checks the package before the publish job. This is separate from uploading the source repository. Use a separate TestPyPI project first if desired. Version 0.4.0 has now been published on PyPI. Users can install the released package directly or use a tagged GitHub source:

```bash
pip install xrocket-pay-sdk==0.4.0
# Alternative: verified GitHub tag / Альтернативный способ
pip install git+https://github.com/nikita133724/xrocket-pay-sdk-python.git@v0.4.0
```

Verified release: https://pypi.org/project/xrocket-pay-sdk/0.4.0/ . The publishing workflow is manual: future versions require a version bump, a reviewed build and a successful release run. Never put API tokens in a workflow file. See [official publishing documentation](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
