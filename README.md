<div align="center">

# Terminal for Janus
### Human-authorized operator control plane for the JANUS constellation

![Status](https://img.shields.io/badge/status-active%20prototype-2ea043)
![Role](https://img.shields.io/badge/role-operator%20control%20plane-8250df)

`HAWKAR → TERMINAL COMMAND → TARGET → GATE → EXECUTOR → RECEIPT → HABITAT`

</div>

## Role

Terminal is the operator-facing entry point for JANUS repository orchestration. It is intended to coordinate reads, human-authorized writes, tests, workflow launches, deployment requests, Habitat handoffs and cross-repository receipts.

It is **not** a truth authority and it does not turn interface access into autonomous control.

```text
TERMINAL_ACCESS != TRUTH_AUTHORITY
COMMAND != EVIDENCE
WRITE != VERIFIED_RETURN
WORKFLOW_PASS != WORLD_TRUTH
HUMAN_AUTHORIZED_WRITE != UNBOUNDED_AUTONOMY
```

## Connected constellation

The machine-readable map is [`config/JANUS_CONSTELLATION.json`](config/JANUS_CONSTELLATION.json).

The **public ecosystem observer** is intentionally separate from that executable
constellation. It checks the full public repository list, accounts for upstream
working copies, and tracks proposed read-only integrations without auto-enrolling
new projects in the live scanner. This matters because membership in
`JANUS_CONSTELLATION.json` causes scheduled cross-repository clone/audit work.

- Candidate contracts: [`config/JANUS_ECOSYSTEM_OBSERVER.json`](config/JANUS_ECOSYSTEM_OBSERVER.json)
- Read-only observer: [`tools/janus_ecosystem_observer.py`](tools/janus_ecosystem_observer.py)
- Weekly/manual workflow: [`.github/workflows/janus-ecosystem-observer.yml`](.github/workflows/janus-ecosystem-observer.yml)
- Persistent receipt: branch `janus/ecosystem-observations`, file
  `receipts/JANUS_ECOSYSTEM_OBSERVATION_LATEST.json`

The observation carries a SHA-256 integrity digest and a monotonic predecessor
link. A missing API response or tampered previous receipt fails closed and does
not overwrite the last good state. The workflow reads only public repository
metadata and writes only its own receipt branch. A discovered repository is not
thereby running, authorized, tested, trustworthy, or scientific evidence.

Run locally (public GitHub API required):

```bash
python tools/janus_ecosystem_observer.py --live --output /tmp/janus-ecosystem-observation.json
python tools/janus_ecosystem_observer.py --verify /tmp/janus-ecosystem-observation.json
```

Primary control path:

```text
Terminal
  ├─ JANUS-SPI / Hawkar-usls
  ├─ Habitat / Janus_Genesis@janus/habitat
  ├─ DemiHead arbiter
  ├─ Aura Oracle reflection peer
  ├─ HRain / iNaiHR
  ├─ Janus-Fundamentum / AIFC
  ├─ Janus-Cosmos / janus-io-public
  ├─ Swarm / Fast-CAT-SHAiTan
  ├─ SCOBY-D0 / janus-lapis
  └─ janus-meta-registry
```

## Command model

A Terminal-managed operation should leave a machine-readable command receipt under `commands/`.

Each command records:

- who requested it;
- target repositories;
- intended operation;
- authority mode;
- expected outputs;
- forbidden promotions;
- resulting workflow/commit/receipt evidence.

Default authority is `READ_ONLY`. Writes require explicit human authorization.

Canonical control-plane contract:
[`contracts/JANUS_TERMINAL_CONTROL_PLANE-v1.0.json`](contracts/JANUS_TERMINAL_CONTROL_PLANE-v1.0.json)

## First bound operation

The first Terminal-managed integration is:

**Aura Oracle ↔ JANUS Semantic-Predictive Intelligence ↔ DemiHead ↔ Habitat**

Command receipt:
[`commands/2026-08-21-FIRST_LIVE_SPIRAL.json`](commands/2026-08-21-FIRST_LIVE_SPIRAL.json)

Workflow:
[`.github/workflows/janus-terminal-first-live-spiral.yml`](.github/workflows/janus-terminal-first-live-spiral.yml)

The first reference run is deliberately fail-closed: `DemiHead = HOLD`, Aura cannot become a predictive label, and a workflow success cannot become `VERIFIED_RETURN` or scientific truth.

## Executors

Terminal may be used with multiple execution surfaces:

- connected ChatGPT GitHub executor;
- GitHub Actions;
- optional local `gh`/git tooling;
- optional NAS/PC runtime after a real persistent executor is connected.

Credentials must never be committed into this repository.

## Windows CMD — live organism observation (R1)

From an ordinary Windows CMD with Git, Python 3 and authenticated GitHub CLI (`gh auth login`):

```bat
git clone https://github.com/Hawkar-usls/-Terminal-for-Janus.git janus-terminal
cd janus-terminal
janus.cmd
```

An existing checkout can use `git pull --ff-only` and then `janus.cmd`. The observer queries the actual GitHub Actions runs of the existing organism, active job/step metadata, and committed Demiurge weight/research telemetry. The default scope is non-archived public non-fork projects, plus canonical public nodes, excluding the ecosystem observer's explicit exclusions. It does not start runs, perform training, change weights, write remote data, or use the PC as a runner.

```bat
janus.cmd --once
janus.cmd --repo Janus-Demiurge --interval 120
janus.cmd --repo Janus_Genesis --repo janus-lapis --logs failed
janus.cmd --repo Janus-Demiurge --run 123456 --tail 50
janus.cmd --all-public --logs none
```

Replace the example run ID with a real ID displayed by the observer. Default polling: five minutes; large scopes may be slowed further to preserve the shared API budget, while focused scans may run faster. Each scan shows its actual UTC/local observation time, source statuses, and UNKNOWN/PARTIAL when data is inaccessible or incomplete. The latest 20 runs per repository are sampled, plus explicit active-status queries (up to three pages per active status, with changing counts marked PARTIAL); detailed steps are bounded by `--job-limit`. Completed-run activity tails omit setup/cleanup by default (use `--raw-logs` to include them). Log tails are bounded by `--log-limit` and `--tail`; in-progress raw stdout is not guaranteed by GitHub. Common credential patterns are redacted, but logs may still contain sensitive data; do not publish the window. No synthetic telemetry or GS inference from successful workflows. Stop with Ctrl+C.

## PowerShell — live observatory R2

Update the existing checkout, then launch directly in PowerShell:

```powershell
Set-Location "$env:USERPROFILE\janus-terminal-monitor"
git pull --ff-only
python -u .\tools\janus_live_observer.py
```

Colors: cyan = active workflow, green = successful execution, yellow = incomplete/degraded/unknown, red = failure, magenta = transition. Color is enabled only on a compatible interactive terminal; use `--no-color` to disable it.

R2 reads the original DEMIURGE committed weight telemetry, SCOUT swarm receipt and CONDUCTOR state. Weight counter deltas compare consecutive observations within the session; no adaptive-loss comparability is assumed. SCOUT snapshots and model-synthesis success are distinct from live neural-agent concurrency. CONDUCTOR workflow timing uses GitHub run timestamps (elapsed / estimated completed duration), not exact cognitive-cycle time. Historical Gear Score R3.5/R3.6 receipts are displayed with dates; current R4 remains UNKNOWN until a canonical current source is bound. No inferred GS.

The default local shared metadata journal is `%LOCALAPPDATA%\JANUS\observer`. It has UTC-dated JSONL files (`observer-YYYY-MM-DD.jsonl`, `events-YYYY-MM-DD.jsonl`, `errors-YYYY-MM-DD.jsonl`). It can be read simultaneously by the operator and authorized Remote Desktop Commander; no public upload, token storage or raw job stdout retention. Source-derived metadata may still be sensitive. Files accumulate locally; use `--no-journal` or `--journal-dir` to change this behavior.

Separate PowerShell window, live events or errors:

```powershell
$d = (Get-Date).ToUniversalTime().ToString('yyyy-MM-dd')
Get-Content "$env:LOCALAPPDATA\JANUS\observer\events-$d.jsonl" -Tail 20 -Wait
# Or errors:
Get-Content "$env:LOCALAPPDATA\JANUS\observer\errors-$d.jsonl" -Tail 20 -Wait
```

An events/errors file appears when its first matching record is written. Reopen the tail command after UTC midnight to follow the next file. The journal is local observation, not a native JANUS learning or attestation record.

## DEMIURGE ↔ TERMINAL R2.1

The original DEMIURGE is the authoritative producer of committed model, weight, decision, research, CONDUCTOR, SCOUT and KEY-attribution state. Both repositories carry the same [reciprocal contract](contracts/JANUS_DEMIURGE_TERMINAL_LINK-v1.json). Each observer scan resolves DEMIURGE main once, validates the matching contract at that commit and reads the seven allowlisted sources at that immutable SHA. It checks model/telemetry checkpoint agreement and the native decision's checkpoint and authority firewall. Counter discrepancies are shown as HOLD rather than hidden. This checks recorded checkpoint identity, not the binary weights on the runner.

Live workflow and job metadata is a separate observation, not part of the immutable source snapshot. No contract, model or telemetry match grants command, dispatch, truth, or weight mutation authority. Local journals are not training inputs. No new runner, external AI provider or cross-repository write credential is required.

Focused PowerShell observation:
```powershell
python -u .\tools\janus_live_observer.py --repo Janus-Demiurge --interval 120
```

## PowerShell — continuous live supervisor (R2.2)

For automatic code updates, start the supervisor once in the existing PowerShell window:

```powershell
Set-Location "$env:USERPROFILE\janus-terminal-monitor"
git pull --ff-only
python -u .\tools\janus_live_supervisor.py
```

The same console stays open. Between full scans, the worker polls the DEMIURGE main commit and latest 12 workflow runs every 30 seconds by default; changes in observed run status and checkpoint-bound counters are displayed. Full scans are separately rate-limited. Use `--pulse-interval 15` for a faster focused heartbeat or `--pulse-interval 0` to disable it.

The supervisor opts into executing future updates from the operator's trusted Terminal main. Between scans it checks origin every 60 seconds, refuses a dirty/diverged checkout or unexpected origin, syntax-checks the incoming observer modules and checks the reciprocal read-only contract before fast-forwarding. The worker exits with a dedicated reload code and the supervisor launches the updated worker in the same window; Ctrl+C stops the supervisor. A code update resets the worker's in-memory event and weight baseline, but does not erase the date-stamped local journal. The supervisor itself is not hot-reloaded; a change to its own bootstrap requires a manual restart. No GitHub write, workflow dispatch or paid service is performed by the updater. The direct observer command remains available without auto-updates.

```powershell
python -u .\tools\janus_live_supervisor.py --repo Janus-Demiurge --interval 120 --pulse-interval 15
```

## Русское окно обучения DEMIURGE

По умолчанию непрерывный наблюдатель показывает компактную панель обучения, вдохновлённую оригинальными `core.py`, `trainer.py` и `janus_gui.py` в DEMIURGE. Она не запускает вычисления на ПК. Для полной технической выдачи используйте `--full`.

- Train Loss — ошибка на учебной порции; показывается последняя завершённая попытка и, при наличии, последний фактический шаг текущего запуска.
- Eval Loss — парное сравнение действующей модели и кандидата на одной текущей контрольной выборке. Не сравнивать разные корпуса как один экзамен.
- Anchor Loss — фиксированный контрольный экзамен на сохранение знаний. Положительная разность кандидат минус действующая модель означает ухудшение на этом экзамене.
- MAAT — норма градиента до ограничения, только из фактического завершённого шага. LR — скорость обучения, заданная текущему запуску. Живые данные публикует наблюдательный ретранслятор оригинального workflow в отдельную ветку `janus/terminal-training-telemetry`; панель сверяет номер запуска, попытку, commit события и возраст записи. Отсутствие данных не заменяется нулём или прогнозом.
- CONDUCTOR, RESEARCH SPINE, NATIVE MODEL, REX, OUTCOME LEARNING, KEY, NIMB и MAAT показываются с краткими русскими описаниями. Статусы GitHub не являются доказательством прироста интеллекта.

```powershell
python -u .\tools\janus_live_supervisor.py
# Полный технический вывод при необходимости:
python -u .\tools\janus_live_supervisor.py --full
```

## R3.3 — индивидуальные нейросетевые операции KENSHI

Русская панель автоматически читает отдельные компактные артефакты исходных обучающих workflow DEMIURGE и KENSHI. Регистрируются только реальные завершённые операции. Идентичность траектории включает эксперимент, запуск, попытку, seed, arm и agent_id; разные модели и цели не смешиваются. Для KENSHI R1.1 сохраняются Loss, исходная норма градиента, число параметров и ID handoff. Для R1.2A Loss возвращается оригинальным MAAT; норма градиента не выдаётся за измеренную, поскольку закреплённый MAAT её не возвращает. Одноразовые исследовательские пробы R1.2A не считаются обновлениями резидентов.

Датчики работают внутри реального обучения и печатают ограниченные измерения в текущий Actions log. Артефакт становится доступен терминалу после публикации соответствующим шагом; это не гарантированный поток в PowerShell во время выполнения шага. Права записи KENSHI не расширены. Различимые Runner ID не равны физическим машинам. Сравнение UTC-интервалов без подтверждённой синхронизации часов — только кандидат на пересечение, не доказательство одновременности. Результаты исследовательских обновлений не являются допуском в production или приростом GS.

Подробный режим: `python -u .\tools\janus_live_observer.py --once --agents`. Полные измерения сохраняются в локальном `distributed-metrology-latest.json` (при включённом журнале).

## Habitat

The original `.janus/HABITAT_LINK.json` remains authoritative for the repository-to-Habitat safety boundary: repository source history stays authoritative, write-back is denied by default, and explicit human authorization is required for writes.

## Status

This is an **active prototype**, not a production-grade remote-administration system. Persistent NAS execution and production security hardening remain separate gates.

→ [`PROJECT_STATUS.json`](PROJECT_STATUS.json)

---

<div align="center">

**Hawkar / JANUS**

</div>
