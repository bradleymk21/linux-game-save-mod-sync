# GameSync + modsync

Save and mod synchronisation for non-Steam (Proton) games across a Steam Deck
and a Linux desktop, using a MEGA account as the transport.

Steam Cloud does not cover games installed outside Steam, and Ludusavi Cloud is
not used here. GameSync fills that gap: **Ludusavi** takes local backups,
**rclone** moves them to MEGA, and a content-based freshness model decides which
side is ahead — so playing on the Deck and then on the desktop does not quietly
destroy a save.

`modsync` is the sibling tool for games whose modding is broken under Proton
(currently Palworld: Steam Workshop integration does not work, so mods are
assembled locally from a Workshop mirror, Nexus archives, and UE4SS).

> This is a personal, purpose-built setup — machine names, Proton prefix IDs and
> paths are specific to the two machines it runs on. Published in case the
> approach is useful; expect to adapt it rather than run it as-is.

## What's here

| Path | |
|---|---|
| `bin/gamesync` | The main tool (Python). Save push/pull, mod-folder sync, status, doctor, self-update, release publishing. |
| `bin/modsync` | Palworld mod acquisition and assembly (bash). |
| `bin/sync-mods-desktop` | One-click "Sync Mods" — runs modsync, then mod pull, then mod push. |
| `bin/modsync-ui` | Mod-sync chooser dialog for desktop and Steam Game Mode. |
| `bin/gamesync-gamemode` | Runs a gamesync command and reports into a dialog (no terminal in Game Mode). |
| `bin/gs-push`, `bin/gs-pull` | Targets for the Steam "Save Push" / "Save Pull" shortcuts. |
| `docs/gamesync.md` | Full GameSync reference — remote layout, freshness model, daily use, hard rules. |
| `docs/modsync.md` | modsync reference — handlers, config format, skip lists. |
| `docs/mac.md` | Using a Mac as a third station (mod uploads and state inspection only). |
| `tests/test_gamesync.py` | Regression tests for the conflict, rollback and config-safety paths. |

## How it works

**Saves.** `push` runs a Ludusavi local backup and rclone-syncs it to
`<remote>/<machine>/saves`. `pull` fetches the peer's backup and restores it
through a temporary Ludusavi redirect that rewrites the peer's Proton prefix and
home directory into this machine's equivalents.

**Freshness is content-based, never wall-clock.** MEGA exposes no usable
modification times, and a stale machine can push "late" with a fresh timestamp.
Instead, `state/ancestors.json` records a content fingerprint per game at the
last successful sync of the pair, and each side is compared against it:

| Comparison | Result |
|---|---|
| peer == local | in sync |
| local == ancestor | peer advanced → restore |
| peer == ancestor | local advanced → skip, push from here |
| both differ, or no record | conflict → skip and warn |

A conflict exits with code 2 as **ACTION REQUIRED** — never as a successful
pull. `pull --force` resolves it by taking the peer, after tarring the local
saves into a safety directory first.

**Mods** use the same three-way model over SHA-256 trees, but a separate state
file and immutable per-set archives; mod files never enter save backups. Games
are handled by exactly one of `gamesync mods` (installed folders synced between
machines) or `modsync` (assembled from upstream sources on each machine), never
both.

**Updates.** Every run compares its own `VERSION` against the remote's. If the
remote is newer, the complete bundle is downloaded, checked against the SHA-256
hashes in `release.json`, syntax-checked, atomically installed, and the command
re-executes. Update one machine, run `gamesync release`, and the other aligns on
its next run.

## Requirements

- Linux (built for Bazzite and SteamOS/Deck) — the sync side needs the games.
- Python 3.10+ (`X | None` annotations), bash 4+.
- [rclone](https://rclone.org/) with a configured MEGA remote.
- [Ludusavi](https://github.com/mtkennerly/ludusavi) (flatpak), used for local
  backup/restore only — `--no-cloud-sync` everywhere.
- `zenity` or `kdialog` for the Game Mode dialogs.

## Install

The tools expect to live in `~/.local/bin`:

```sh
install -m755 bin/* ~/.local/bin/
gamesync doctor
```

`doctor` checks the remote, Ludusavi, the game list and per-machine state, and
pulls any newer release. See [docs/gamesync.md](docs/gamesync.md) for the remote
layout the tools expect and for the publishing workflow.

## Tests

```sh
python3 tests/test_gamesync.py
```

Covers mod-pull conflict handling, transactional rollback when publishing a mod
removal fails, the one-click script stopping before push on ACTION REQUIRED,
version pinning between `gamesync` and `modsync`, and that cloud-supplied game
configs are parsed as data rather than sourced as shell.

## Security notes

- Credentials live only in the local rclone config; nothing authenticating is
  ever written to the remote or to this repo.
- Cloud-supplied `<game>.conf` files are parsed with a strict key allowlist, so
  a tampered config cannot execute shell.
- Downloaded bundles and mod archives are SHA-256 verified before install, and
  tar members are rejected if they escape their extraction root.

## License

GPLv3 — see [LICENSE](LICENSE).
