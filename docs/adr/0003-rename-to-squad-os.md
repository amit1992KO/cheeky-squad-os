# ADR 0003: Rename the product to Squad OS

- Status: accepted
- Date: 2026-11-30

## Context

The plugin shipped as `cheeky-squad-os` through 1.2.0. The owner decided the product
name should not carry the company name. The name is load-bearing in four places a user
touches: the marketplace and plugin ID, the slash-command namespace, the repository
URL, and the Python package the exporter runs from.

## Decision

The product is **Squad OS**. Its identifier is `squad-os` everywhere an identifier is
needed:

| Was | Is |
| --- | --- |
| plugin and marketplace `cheeky-squad-os` | `squad-os` |
| `/cheeky-squad-os:squad-onboard` | `/squad-os:squad-onboard` |
| repository `cheeky-amit/cheeky-squad-os` | `amit1992KO/squad-os` |
| Python package `cheeky_squad_portability` | `squad_portability` |
| distribution `cheeky-squad-portability` | `squad-os-portability` |
| schema `$id` under `https://cheeky-squad-os.dev/` | under `https://github.com/amit1992KO/squad-os/` |

It is a clean break. A Claude Code plugin has exactly one name, so the old plugin ID
cannot be kept as an alias, and no compatibility shim is shipped.

What does not change: the `squad-export` command, the nine skill names, every file
under `.squad/`, the shape of the manifest and roster schemas (only their `$id`
moves, see below), and receipts. The copyright holder is a person's name, not the
product, and stays. The repository also moved from the `cheeky-amit` account to
`amit1992KO` when it was renamed; the account is a person's, not the product's.

Schema `$id` values moved off `cheeky-squad-os.dev`, a domain this project never
controlled, to URLs under the repository. They remain identifiers, not download links.

## Alternatives considered

- **Rename the display name only.** Keeps installs working, but leaves the old name in
  every command a user types, which is the place the name is seen most.
- **Also shorten the skill names** (`/squad-os:onboard`). Tidier, but it rewrites every
  cross-reference between skills and every worked example for no change in behavior.
  Left for a later decision.

## Consequences

- Breaking for anyone who installed the plugin: they uninstall `cheeky-squad-os` and
  install `squad-os`. It ships in a major version.
- A project's existing `.squad/` state and exported snapshots keep working. Role files
  generated before the rename may still print `/cheeky-squad-os:` commands in their
  text; regenerating the role refreshes them.
- GitHub redirects the old repository URL, so existing clones and links keep working,
  but the marketplace command in the docs uses the new one.
- Past changelog entries and ADRs 0001 and 0002 keep the name they were written under.
