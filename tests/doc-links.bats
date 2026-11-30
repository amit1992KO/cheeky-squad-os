#!/usr/bin/env bats
# Tests for tests/doc-links.sh, the check that every relative link in a
# tracked Markdown file points at a path the repository tracks.
#
# Each test builds a throwaway git repository, because the script compares
# links with `git ls-files`, not with the disk: that is what makes a
# wrong-case link fail on macOS, where the disk would say the file exists.

setup() {
  SCRIPT="$BATS_TEST_DIRNAME/doc-links.sh"
  REPO="$(mktemp -d)"
  git -C "$REPO" init -q
  mkdir -p "$REPO/docs/assets"
  printf '# Design\n' > "$REPO/docs/ARCHITECTURE.md"
  printf 'png\n' > "$REPO/docs/assets/hero.png"
}

teardown() {
  rm -rf "$REPO"
}

# check <readme-body> — writes README.md, tracks everything, runs the script
# from inside the throwaway repository.
check() {
  printf '%s\n' "$1" > "$REPO/README.md"
  git -C "$REPO" add -A
  cd "$REPO"
  run bash "$SCRIPT"
}

@test "passes when every relative link names a tracked file or folder" {
  check '[design](docs/ARCHITECTURE.md#rules) [folder](docs/) <img src="docs/assets/hero.png">'
  [ "$status" -eq 0 ]
  [[ "$output" == *"all relative links resolve"* ]]
}

@test "fails and names the file and the target of a link to a missing path" {
  check '[design](ARCHITECTURE.md)'
  [ "$status" -eq 1 ]
  [[ "$output" == *"file=README.md"* ]]
  [[ "$output" == *"ARCHITECTURE.md"* ]]
}

@test "fails on a link whose case differs from the tracked path" {
  check '[design](docs/architecture.md)'
  [ "$status" -eq 1 ]
}

@test "fails on a file that exists on disk but is not tracked" {
  printf 'draft\n' > "$REPO/docs/draft.md"
  printf '%s\n' '[draft](docs/draft.md)' > "$REPO/README.md"
  git -C "$REPO" add README.md docs/ARCHITECTURE.md
  cd "$REPO"
  run bash "$SCRIPT"
  [ "$status" -eq 1 ]
}

@test "checks reference definitions, HTML attributes and titled links" {
  check '[a]: gone-a.md
<a href="gone-b.md">b</a> <img src='"'"'gone-c.png'"'"'> [d](gone-d.md "title")'
  [ "$status" -eq 1 ]
  [[ "$output" == *"gone-a.md"* && "$output" == *"gone-b.md"* ]]
  [[ "$output" == *"gone-c.png"* && "$output" == *"gone-d.md"* ]]
}

@test "ignores code, absolute URLs, anchors and template placeholders" {
  check '`[code](gone.md)` [url](https://example.com/gone.md) [anchor](#top) [tpl](${ROOT}/gone.md)
```
[fenced](gone.md)
```'
  [ "$status" -eq 0 ]
}

@test "checks only the files named as arguments" {
  printf '%s\n' '[broken](gone.md)' > "$REPO/README.md"
  git -C "$REPO" add -A
  cd "$REPO"
  run bash "$SCRIPT" docs/ARCHITECTURE.md
  [ "$status" -eq 0 ]
}
