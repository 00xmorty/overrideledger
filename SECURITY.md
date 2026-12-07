# Security

## Scope

`overrideledger` is a read-only diagnostic. It exports two macOS `defaults`
domains (`com.apple.liveactivitiesd`, and the currentHost
`com.apple.accessibility.AXVisualSupportAgent`) and prints what it finds.

It does not:

- write to any domain, plist, TCC database or System Settings value
- call `tccutil`, `sudo`, `launchctl` or `killall`
- open network connections or send telemetry
- run as root or request elevated privileges

## Data it prints

Bundle identifiers, indicator record values, `KnownClients` names and an
authorization-event timestamp. No usernames, hostnames, serial numbers, file
paths or document names.

A snapshot therefore reveals which apps on your Mac hold indicator records. That
is the point of the audit, but treat snapshots as machine-local data and read
them before sharing.

## Reporting a vulnerability

Open a private security advisory on this repository
(https://github.com/00xmorty/overrideledger/security/advisories/new) rather than a
public issue. Please include the macOS version, the command you ran, and the
observed vs expected behaviour. Never attach a raw snapshot from someone else's
machine.

## Design constraints that are intentional

- Unknown data is reported as `NOT_MEASURED` / `UNKNOWN`, never as "clean".
- A missing `AppAuthorizationRecords` key on a pre-27.3 build is not treated as
  evidence of anything.
- The tool never suggests or performs hiding of security indicators.
