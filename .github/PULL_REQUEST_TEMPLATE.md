## Summary

<!-- The smallest view that makes the change clear: a diff sketch, a tree, or pseudocode. -->

## Evidence

- **Before:** <!-- the failing test, output or screenshot -->
  **After:** <!-- the same, passing -->

## Merge danger

**Door:** <!-- two-way if reverting the merge undoes everything; one-way if it cannot be walked back (a rename, a deleted record, a changed schema ID) -->

**Blast radius:** <!-- one word for what a mistake here would touch (installs, exports, links, docs), then how -->

## Checklist

- [ ] The full local gate in CONTRIBUTING.md passes
- [ ] Code, tests and documentation changed together
- [ ] Each new behavior claim is labelled mechanically enforced, sandbox-enforced, instructional or unsupported
- [ ] CHANGELOG.md has an entry under Unreleased
