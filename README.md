# OverrideLedger

[![CI](https://github.com/00xmorty/overrideledger/actions/workflows/ci.yml/badge.svg)](https://github.com/00xmorty/overrideledger/actions/workflows/ci.yml)

Read a Mac's `AppAuthorizationRecords` state — the records behind the macOS 27.3
"System & App Protection Override" indicator — and see which bundles have a
record, whether the indicator is active or **suppressed**, and what changed
between two snapshots.

One file. Python 3 standard library. No sudo, no writes, no network, no telemetry.

## Why

macOS 27.3 added a second accessibility-style permission and a blue (later white)
indicator while any app holds it. Public workarounds for hiding that indicator
work by writing an authorization record with the value `0` into
`com.apple.liveactivitiesd` — per user, no admin password. That means an app can
quietly stop showing the indicator while keeping whatever control it already
had.

`overrideledger` answers a narrow, honest question:

> Which bundles currently have an indicator authorization record, and which of
> those records are set to suppressed?

It does **not** tell you which app can control which app, and it does not read
TCC grants.

## What it reads

| Source | Data |
|---|---|
| `com.apple.liveactivitiesd` | `AppAuthorizationRecords` (bundle → int), `KnownClients`, `LastAuthorizationStatusEventDate` |
| `com.apple.accessibility.AXVisualSupportAgent` (currentHost) | `NSStatusItem Visible*` keys |

Both are exported read-only with `defaults export <domain> -`.

## Install

```bash
git clone https://github.com/00xmorty/overrideledger.git
cd overrideledger
./overrideledger.py            # macOS 27.3+: full report
```

or without cloning:

```bash
curl -fsSLO https://raw.githubusercontent.com/00xmorty/overrideledger/main/overrideledger.py
chmod +x overrideledger.py
./overrideledger.py
```

## Usage

```bash
./overrideledger.py                                  # human report
./overrideledger.py --json                           # machine-readable snapshot
./overrideledger.py --save snap-1.json               # snapshot for later diffing
./overrideledger.py --save snap-2.json               # ... after a macOS update
./overrideledger.py --diff snap-1.json snap-2.json   # what changed
./overrideledger.py --input exported.plist           # offline: audit an exported plist
```

### Real output on macOS 26.6.2 (this project's test host)

```
$ ./overrideledger.py
OverrideLedger — macOS control-indicator authorization audit
Host: macOS 26.6.2   Mode: live   Captured: 2026-12-07T20:32:43+01:00

NOT_MEASURED  com.apple.liveactivitiesd → AppAuthorizationRecords
  reason: key AppAuthorizationRecords absent on this macOS build
  observed instead — known clients (3): com.apple.controlcenter, com.apple.chronod, com.apple.WorkflowKit.ShortcutsViewService
  observed instead — last authorization event: 2026-11-11T17:47:03Z
  no record is reported as absent-suppression; absence is not evidence of no permission
...
```

That is the intended behaviour on any pre-27.3 Mac: say `NOT_MEASURED` with a
reason instead of inventing a clean bill of health.

### On a Mac with records

```
MEASURED  com.apple.liveactivitiesd → AppAuthorizationRecords
  records: 2   suppressed: 1
  [ACTIVE    ] com.example.windowmanager = 1
  [SUPPRESSED] com.example.hiddenhelper = 0
```

(`com.example.*` above comes from a synthetic test fixture, not from a real Mac.)

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Records measured, nothing suppressed |
| `2` | Records measured and at least one bundle is `SUPPRESSED` |
| `3` | `NOT_MEASURED` — key or domain absent on this build |
| `4` | Usage error (unreadable fixture, foreign snapshot) |

Script it: `./overrideledger.py --json || [ $? -ne 2 ]` to alert only on suppression.

## Interpreted semantics (read this before trusting a label)

- The `0` / `1` record values are interpreted from public 27.3 workarounds that
  hide the indicator by writing `0`. Apple documents neither the key nor the
  value mapping. Treat `SUPPRESSED` as *"this bundle's indicator record is off"*,
  not as an Apple-guaranteed label.
- `KnownClients` and `LastAuthorizationStatusEventDate` are context only. They
  are not permissions.
- Records absent ≠ permissions absent. On 26.x the key does not exist at all.
- Per-app scope, *Ask First* / *At Any Time* and actual TCC grants live in TCC and
  System Settings. This tool does not read them and does not claim to.

## Safety

- Read-only: no `defaults write`, no `tccutil`, no sudo, no launchd changes.
- No network access, no telemetry, no upload.
- Output lists bundle identifiers only (no usernames, serial numbers, or paths).
  Review a snapshot before sharing it publicly.
- Do not use this to hide a security indicator. It reports suppression; it never
  performs it.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 11 fixture-based tests
```

Fixtures are synthetic plists under `tests/fixtures/`. CI runs the suite on
macOS and Linux, plus a live read-only run on macOS.

## License

MIT — see [LICENSE](LICENSE).
