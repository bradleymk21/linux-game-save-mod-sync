# Releasing v24 — run this on the Deck or Bazzite

Temporary handover note. Delete this file when v24 is published and this
branch is merged.

**Do not release from the Mac.** It sits on v16, and `gamesync release` uploads
whatever is in `~/.local/bin` — publishing from there would revert everything
since v16, including v22's running-game guard. Fixing that is most of what this
release is.

## What changed

Four fixes, all in `bin/gamesync` except the `MS_VERSION` bump in `bin/modsync`.

**1. `update` is allowed on unrecognised machines.** The gate in `main()` only
let an unknown machine run `release`, so the publishing station was the one
machine that could never update itself. That is why the Mac drifted seven
releases behind while still being allowed to publish. Runtime sync commands
stay blocked. `cmd_update` no longer installs Linux `.desktop` files on a
machine that has no use for them.

**2. `release` refuses to publish a stale bundle.** Version numbers cannot tell
"newer" from "merely higher", so bumping `VERSION` on old code passed every
check. Two guards now:

- `cmd_update` records what it installed in
  `~/.local/share/gamesync/installed-release.json`. If that is lower than the
  remote's current version, `release` stops and tells you to update first.
- Every bundle file's SHA-256 is compared against the published `release.json`,
  and the changed set is printed. A normal release lists one or two files. If
  *all seven* differ and the machine has no install record, it stops — that is
  the signature of a stale bundle, not a rewrite. `--yes` overrides.

A successful release records its own version, so consecutive releases from one
machine still work.

**3. The `process_match` gap is visible.** `mods add` accepts
`--process <executable>`, and all three running-game check sites warn when a
root has no match token. Previously an empty token made `mod_root_busy` answer
"not running" unconditionally, so the close-the-game-first check silently
protected nothing for every hand-added game. Given v22 exists because loaded
files were replaced under a running Palworld, this was the same hazard one
layer up.

**4. Python floor is stated.** Under 3.10 the script died at import with
`TypeError: unsupported operand type(s) for |`. It now exits with the reason.

## Steps

```sh
# 1. Confirm this machine is current BEFORE changing anything.
gamesync update
gamesync doctor

# 2. Take the branch.
git clone https://github.com/bradleymk21/linux-game-save-mod-sync.git
cd linux-game-save-mod-sync
git checkout v24-release-safety

# 3. Tests, then install the bundle.
python3 -m unittest discover -s tests -v      # 11 tests
install -m755 bin/* ~/.local/bin/

# 4. Sanity-check the new guards on real data.
gamesync mods list
gamesync doctor

# 5. Publish, then append the changelog entry below.
gamesync release
```

`release` will print the changed-file list — expect `gamesync` and `modsync`
only. If it names all seven, stop: the machine is stale.

## Changelog entry to append

```
## v24 — 2026-07-20: release safety + visible mod guard

The Mac publishing station was found seven releases behind (v16 vs v23)
while still being permitted to publish. `gamesync release` uploads whatever
is in ~/.local/bin, so a version bump there would have republished v16 as an
upgrade and reverted v22's running-game guard on both machines. Nothing was
published; this release closes the path.

- `update` is now permitted on machines with no recognised identity. The
  publishing station could previously never update itself, which is how the
  drift happened. Runtime sync commands remain blocked, and desktop entries
  are no longer installed on non-gaming machines.
- `release` refuses to publish from a bundle that predates the remote.
  `update` records the installed version; `release` refuses if it is lower
  than the remote's, prints the SHA-256 changed-file set against the
  published release.json, and stops if every file differs with no install
  record. `--yes` overrides for a genuine whole-suite rewrite.
- `gamesync mods add` accepts `--process <executable>`, and the three
  running-game check sites now warn when a mod root has no match token. An
  empty token made the check pass unconditionally, so every hand-added game
  had no protection while appearing to. Slay the Spire 2 was unaffected (its
  token is set automatically).
- gamesync exits with an explanatory message on Python < 3.10 instead of an
  opaque TypeError at import.
- 11 unit tests pass, including a mutation-checked test that the staleness
  guard actually blocks a v16-publishing-over-v23 scenario.

REQUIRED ACTIONS:
- bazzite: none; the next GameSync command installs v24 automatically.
- Mac: run `gamesync update` (now permitted) to leave v16 behind. Until it
  does, do not release from it.
- user: mod roots added by hand have no running-game guard. Check
  `gamesync mods list` and re-add with --process where it matters.
```
