# Security policy

## Supported versions

Security fixes land on `main` and ship in the next release. Only the latest release is
supported.

## Reporting a vulnerability

Report privately through GitHub:
<https://github.com/cheeky-amit/cheeky-squad-os/security/advisories/new>

Please do not open a public issue for a vulnerability. Include the version, the
platform, and the smallest input that reproduces it: a roster, a manifest, a receipt,
or the JSON a hook received.

## What counts

This project makes specific safety claims, and a way around any of them is in scope:

- The exporter writes or deletes a file outside the target boundary, or one its
  receipt does not own.
- `apply` proceeds with a plan ID that does not match the current inputs.
- The Claude permission hook auto-approves a write outside a role's declared scope, a
  reserved `.squad/` file, or a file that configures an agent harness, git, or CI.
- A script in `hooks/` or `skills/**/scripts/` executes content taken from a roster,
  manifest, or receipt without your approval of that exact content. (`squad-env`
  running a role's install commands after you approve the printed batch is the
  designed behavior, not a vulnerability.)
- An export includes private state (`.squad/partner.md`, `.env*`, role workspaces).

## What does not

The permission hook approves or defers; it never denies. A human approving an
out-of-scope prompt is the system working as designed. Codex file ownership is
instructional and is documented as such in
[docs/compatibility-security.md](docs/compatibility-security.md).
