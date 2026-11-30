# Activate this squad in Hermes Agent

Project skills load only from a trusted repository. From the repository root, trust it once (this records the root in `skills.trusted_project_dirs` in your Hermes `config.yaml`):

```sh
hermes skills trust
```

Then start a new session, check the skills are listed, and ask for the lead skill:

```sh
hermes skills list
```

Use the `acme-dportability-hdemo-squad-lead` skill to dispatch the squad.

Hermes registers no Squad OS lifecycle hooks. Tool limits, models and file ownership per role are instructions only.
