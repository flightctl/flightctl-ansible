# Ansible Collection for Flight Control Service

Ansible collection (`flightctl.core`) for managing Flight Control resources via its API.

## Dev Environment

- Python 3.12 or later is required; `pyproject.toml` targets py312 and `tests/config.yml` sets `python_requires: '>=3.12'`.
- ansible-core 2.16.0 or later is required (see `meta/runtime.yml` and `README.md`).
- `ansible-test` only works when the repo is checked out as `ansible_collections/flightctl/core` inside a parent directory named `ansible_collections` (enforced by `tox.ini` `commands_pre`).
- Integration tests additionally require a running Flight Control instance and `~/.config/flightctl/client.yaml`; run `make write-integration-config` to generate `tests/integration/integration_config.yml` from it.

## Build

- Build the collection tarball: `ansible-galaxy collection build`
- Install locally for testing: `ansible-galaxy collection install . --force`
- Build the downstream (`redhat.edge_manager`) variant: `cd ci && ./downstream.sh -b` (also supports `-s` sanity, `-u` unit, `-i` integration via temporary build).

## Test

- Unit tests: `make unit-test` (runs `ansible-test units --docker`)
- Sanity tests: `make sanity-test` (runs `ansible-test sanity --docker`)
- Integration tests: `make integration-test` (runs `ansible-test integration --docker`; requires the setup described under Dev Environment)
- Connection-plugin integration test: set `ansible_flightctl_device_name` in `tests/integration/targets/connection_flightctl_console/test_connection.yml` to your onboarded device, then run `make integration-test-connection` (marked unsupported in CI, needs `--allow-unsupported`)
- Lint everything: `tox -e lint` (runs `pre-commit run -a`)
- Via tox: `tox -e unit`, `tox -e sanity`, `tox -e docs` (docs build additionally requires `rsync`)
- Unit tests live in `tests/unit/` (pytest, files named `test_*.py`); integration tests live in `tests/integration/targets/<target_name>/` with `tasks/main.yml` or `runme.sh`.

## Code Style

- Formatting and linting run through pre-commit (`tox -e lint` or `pre-commit run -a`).
- black formats code (py312 target, default 88-char lines); isort uses the `black` profile.
- flake8 and ruff also run in pre-commit; pylint runs with the overrides in `pyproject.toml` (ignores `tests/` and `plugins/modules`).
- mypy runs against Python 3.12 with `plugins/modules` excluded (see `pyproject.toml`).
- Shell scripts are checked by shellcheck via pre-commit.

## Architecture

The project has three logical parts:

- **API modules** — `plugins/modules/` holds the user-facing modules (`flightctl_resource`, `flightctl_resource_info`, `flightctl_certificate_management`, `flightctl_image_builder`, etc.). They are thin wrappers that delegate to `plugins/module_utils/`, where the shared client and API logic lives: `api_module.py` and `imagebuilder_module.py` wrap the flightctl-client SDK, `runner.py` and `options.py` drive module execution, `resources.py` handles resource kinds, `config_loader.py` reads `client.yaml`, `oidc_auth.py` handles OIDC. `plugins/doc_fragments/` holds shared Ansible documentation fragments (`auth`, `state`).
- **Connection plugin** — `plugins/connection/flightctl_console.py` connects to device consoles over raw websockets (not the flightctl-client SDK); it shares only `config_loader.py` from `module_utils`.
- **Inventory plugin** — `plugins/inventory/flightctl.py` provides a dynamic inventory of Flight Control devices; it calls the flightctl-client SDK directly and reuses `config_loader.py`, `exceptions.py`, and `sdk_utils.py` from `module_utils`.

Supporting files: `meta/runtime.yml` (collection action group and `requires_ansible` constraint), `galaxy.yml` (collection namespace/name/version metadata), `demo/` (example playbooks; see `demo/README.md`), and `changelogs/fragments/` (changelog fragments consumed by `antsibull-changelog release`).

## Changelog and Releases

- Add a changelog fragment in `changelogs/fragments/` for user-visible changes; release with `antsibull-changelog release` (see `CONTRIBUTING.md`).
- Collection version lives in `galaxy.yml`; update README install examples to match on release.
- Downstream builds rename `flightctl.core` to `redhat.edge_manager` via `ci/downstream.sh`.

## CI

- GitHub Actions run on PRs to `main`: unit tests (`.github/workflows/unit-tests.yaml`), sanity tests (`.github/workflows/sanity-tests.yaml`), integration tests (`.github/workflows/integration-tests.yaml`), and Galaxy import checks (`.github/workflows/galaxy-importer.yaml`).
- Unit and sanity workflows each run an upstream job and a downstream job (`ci/downstream.sh -u` / `-s`) that must both pass.
- Integration tests run on PRs only when runtime files change (`plugins/**`, `tests/integration/**`, `tests/config.yml`, `meta/runtime.yml`, `galaxy.yml`, `requirements.txt`, `ci/downstream.sh`, or the workflow itself); both integration workflows also support manual `workflow_dispatch` runs.
- Integration CI starts a Flight Control instance (pinned by `FLIGHTCTL_REF` in the workflow) before running the collection tests.
- Downstream (`redhat.edge_manager`) integration runs from `.github/workflows/integration-tests-downstream.yaml` via `workflow_dispatch` as part of the release process (see `CONTRIBUTING.md`).
- Do not add the path-filtered integration workflow to required status checks without a sentinel job that reports success on skip; otherwise docs-only PRs block on a pending check.

## Commit Messages

- Follow the existing Jira-keyed convention: `EDM-XXXX: summary of change` (see `git log`).
- Use `NO-ISSUE: summary` only when no ticket applies.
