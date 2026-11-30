# Documentation

Start with the [README](../README.md) for what Squad OS does and how to install it.
Everything below goes deeper.

## Design

| Read | For |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | The design: hard rules, skills, hooks, data files |
| [LOGIC.md](LOGIC.md) | Decision flow of each hook and skill, as diagrams |
| [ROADMAP.md](ROADMAP.md) | What is shipped and what is next |

## Exporting a squad

| Read | For |
| --- | --- |
| [portability.md](portability.md) | Export destinations, plans, receipts |
| [compatibility-security.md](compatibility-security.md) | What each provider enforces, and what is only instruction |
| [providers/claude.md](providers/claude.md) | Activating an export in Claude Code |
| [providers/codex.md](providers/codex.md) | Activating an export in Codex |
| [providers/hermes.md](providers/hermes.md) | Activating an export in Hermes Agent |
| [providers/openclaw.md](providers/openclaw.md) | Activating an export in OpenClaw |
| [orca.md](orca.md) | Running the roles as Orca workers, one worktree each |

## Decisions

Each record states one decision, the alternatives it beat, and what follows from it.

| Record | Decision |
| --- | --- |
| [0001](adr/0001-separate-cadence-from-destination.md) | Separate execution cadence from export destination |
| [0002](adr/0002-vendored-snapshots-and-runtime-owner.md) | Export vendored snapshots with one runtime owner |
| [0003](adr/0003-rename-to-squad-os.md) | Rename the product to Squad OS |
| [0004](adr/0004-provider-adapter-registry.md) | Compile and own exports through a provider adapter registry |
| [0005](adr/0005-squad-ontology-as-markdown.md) | The squad ontology is Markdown, exported to SKOS |
| [0006](adr/0006-orca-as-dispatch-plan.md) | Run a squad through Orca as a dispatch plan, not a provider |

## Reference

| Read | For |
| --- | --- |
| [workflows-runtime-reference.md](workflows-runtime-reference.md) | The Claude Code Workflow runtime that `squad-workflow` targets |
| [research/](research/) | Primary-source research behind the provider formats |
| [assets/hero-src/](assets/hero-src/README.md) | How the README hero image is rebuilt |

## Project

| Read | For |
| --- | --- |
| [CHANGELOG.md](../CHANGELOG.md) | Release history |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | Repository layout, rules for changes, the full local gate |
| [SECURITY.md](../SECURITY.md) | Reporting a vulnerability and what is in scope |
| [examples/](../examples/README.md) | Worked squads, one per cadence |
