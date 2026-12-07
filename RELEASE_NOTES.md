# overrideledger v0.1.0

First public release: a read-only audit of macOS 27.3's control-indicator
authorization records.

## What it does

- Reads `com.apple.liveactivitiesd` → `AppAuthorizationRecords` and lists every
  bundle with a record, labelled `ACTIVE` (1), `SUPPRESSED` (0) or `UNKNOWN`.
- Reads the currentHost `com.apple.accessibility.AXVisualSupportAgent`
  `NSStatusItem Visible*` keys when present.
- `--json` for machine output, `--save` / `--diff` for before/after comparison
  (e.g. across a macOS point update).
- `--input <plist>` audits an exported plist offline, no live query.

## Honesty guarantees

- A missing key is reported as `NOT_MEASURED` with the reason, never as "clean".
- `KnownClients` / `LastAuthorizationStatusEventDate` are labelled *context*, not
  permissions.
- The `0`/`1` mapping is documented as an interpretation of public 27.3
  workarounds; Apple documents neither the key nor the values.
- Per-app scope, Ask First / At Any Time and TCC grants are explicitly out of
  scope.

## Verification

- 11 fixture-based unit tests (`python3 -m unittest discover -s tests -v`),
  green on macOS and Linux CI.
- Live read-only run verified on macOS 26.6.2, where the key is absent and the
  tool correctly reports `NOT_MEASURED` (exit 3) instead of a false negative.
- Exit codes: 0 clean / 2 suppression found / 3 not measured / 4 usage error.

## Safety

No writes, no `tccutil`, no sudo, no network, no telemetry. Bundle identifiers
only in output.

## Known limits

- Full `AppAuthorizationRecords` coverage could only be exercised with synthetic
  fixtures here: the maintainer's host runs macOS 26.6.2. Reports from real 27.3
  hosts are the useful next input — please open an issue with a redacted
  structure only (keys/values, no unrelated personal data).
