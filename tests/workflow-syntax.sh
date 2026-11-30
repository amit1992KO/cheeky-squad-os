#!/usr/bin/env bash
# workflow-syntax.sh — parse a Workflow script the way the Workflow runtime does.
#
# A Workflow script is not a Node module. The runtime reads `export const meta`
# as a literal and runs the rest as the body of an async function, so top-level
# `await` and top-level `return` are both legal in it. `node --check` knows
# none of that: it treats the file as an ES module (because of `export`) and
# rejects the top-level `return`. Which Node versions notice depends on their
# module-detection rules, so that check passed for a while and then broke CI
# without the template changing.
#
# This parses the body as an AsyncFunction instead. Nothing is executed.
#
# Usage: tests/workflow-syntax.sh [path]   (default: the shipped template)
# Exit 0 if it parses, 1 with the parser's message if it does not.

set -euo pipefail

FILE="${1:-templates/squad-dispatch.workflow.js}"

# The single-quoted program is JavaScript; its ${...} are template literals.
# shellcheck disable=SC2016
node -e '
const fs = require("fs");
const file = process.argv[1];
const source = fs.readFileSync(file, "utf8");
if (!/^export const meta = \{/m.test(source)) {
  console.error(`${file}: a Workflow script must declare \`export const meta = {...}\``);
  process.exit(1);
}
const body = source.replace(/^export const meta = /m, "const meta = ");
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
try {
  new AsyncFunction(body);
} catch (error) {
  console.error(`${file}: ${error.message}`);
  process.exit(1);
}
console.log("workflow template: parses");
' "$FILE"
