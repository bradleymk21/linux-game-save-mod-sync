# GameSync — READ THIS FIRST (any machine, any session)

Syncs non-Steam (Proton) game saves between the Bazzite desktop
(user `bazzite`) and the Steam Deck (user `deck`) via this Mega account.
**This folder (`mega:gamesync/tools/`) is the single source of truth** for
the script, the shared game list, and what has changed. An agent session on
either machine should read this README and CHANGELOG.md before making
changes, and publish anything it changes back here (see "Publishing").

## New session bootstrap (any agent)

You are on one of the two machines (`whoami`: `bazzite` or `deck`). Both
have: the `mega:` rclone remote configured, `gamesync` in `~/.local/bin`
(self-updating), and Ludusavi as a flatpak. Standard session loop:

1. Read the TAIL of `tools/CHANGELOG.md` (newest entries at the bottom).
2. Run `gamesync doctor` (this also auto-updates the script bundle).
3. Apply any REQUIRED ACTIONS listed for THIS machine that are not yet
   marked applied by a later entry.
4. Verify what you did, APPEND an applied-entry to CHANGELOG.md (never
   rewrite history), and upload it back with
   `rclone copyto --ignore-times`.

Agent ground rules, in addition to "Hard rules" below:
- ASK THE USER before `gamesync pull --force`, `gamesync mods pull
  --force`, or anything else that overwrites live saves/mods — even if a
  changelog entry instructs it. Confirm the game is closed.
- Ask before shutting down/restarting Steam (needed for localconfig.vdf
  edits; back the file up first — beware: an app id appears multiple
  times in that file, the real app block is the one followed by `{`).
- Never put credentials in files uploaded to the remote.
- Palworld mod assembly is a sibling system: read
  `mega:gamesync/modsync/README.md` (tool: `~/.local/bin/modsync`, included
  in the verified GameSync bundle, launch-option wrapper).

## Remote layout

    gamesync/
      bazzite/saves/      Ludusavi backup set pushed from Bazzite (live)
      steamdeck/saves/    Ludusavi backup set pushed from the Deck (live)
      <machine>/mods/<game>/manifest.json  current mod-set pointer + hashes
      <machine>/mods/<game>/objects/<fingerprint>.tar.gz  immutable mod bundle
      snapshots/<machine>/<id>/  immutable archive of the live set at each
                                 successful push (10 newest kept); list with
                                 `gamesync snapshots`, recover with the
                                 rclone sync line it prints
      games.list          shared allowlist of games to sync (canonical)
      state/<machine>.json  last command/version each machine reported
      state/ancestors.json  per-game content fingerprint at last successful
                            sync of the pair — the basis of all freshness
                            decisions (written only by successful pulls)
      state/mod-ancestors.json  equivalent three-way history for mod sets
      mod-inbox/<game>/         validated cloud install queues for folder mods
      tools/
        gamesync            canonical script (Python)
        VERSION             integer; machines self-update when it's higher
        release.json        version + SHA-256 of every bundle file; update
                            verifies each download against it
        gamesync-gamemode   dialog wrapper for Steam Game Mode
        gs-push, gs-pull    Steam "Save Push"/"Save Pull" shortcut targets
        modsync-ui          Desktop/Game Mode chooser for mod synchronization
        sync-mods-desktop   one-click conflict-aware mod workflow
        modsync             Palworld acquisition/assembly tool
        megamods           Mac-only cloud inbox classifier (not in bundle)
        README.md           this file
        CHANGELOG.md        append-only history + required per-machine actions
        archive/            superseded runbooks (historical)

## How machines stay aligned (no double handling)

- Every `gamesync` command first compares its own `VERSION` constant with
  `tools/VERSION`; if the remote is newer it installs the COMPLETE bundle
  (GameSync, modsync, and wrappers, each SHA-256-verified against
  release.json and syntax-checked) and re-executes. So: **update one machine, run
  `gamesync release`, and the other machine aligns automatically the next
  time gamesync runs — wrappers included.**
- The game list is read from `games.list` on every push/pull. Manage with
  `gamesync games add/remove <name>` on either machine.
- Save sync, mod sync, status, and doctor publish a schema-v2 heartbeat to
  `state/<machine>.json`, preserving the latest save/mod result and installed
  GameSync/modsync versions.

## Freshness model (v6) — content-based, never wall-clock

Timestamps are advisory only (Mega stores no modtimes and a stale machine
can push "late" with a fresh backup timestamp). Decisions compare SHA-1
content fingerprints of local live saves and the peer backup against the
shared ancestor in `state/ancestors.json` (content at last successful sync):
peer==local → in sync; local==ancestor → restore peer; peer==ancestor →
skip, push from here; both changed or no record → conflict, skip and warn
(`pull --force` takes the peer). First sync of a game that exists on both
machines always needs one explicit `--force` (or a push) to seed history.
Save uploads, downloads, and shared-list refreshes use `--ignore-times`:
MEGA exposes neither hashes nor usable modtimes, so ordinary rclone
comparison would otherwise miss changed files whose byte size stayed equal.

Other v6 safeties: push/pull refuse while the game's Proton prefix has a
running process; a lock allows one gamesync at a time; push uploads
per-game and never uploads a game whose fresh backup failed; restores
verify every file's hash on disk afterwards.

## Daily use

Play on machine A → `gamesync push` on A → `gamesync pull` on B → play on B.
In Game Mode the Steam shortcuts **Save Push** / **Save Pull** do the same
and show the result in a dialog. `pull --force` resolves conflicts by
taking the peer (a tar.gz of local saves is kept in
`~/.local/share/gamesync/safety/` first). Never play the same game on both
sides without syncing. A conflict or first-sync ambiguity exits with code 2
and appears as **ACTION REQUIRED**, never as a successful pull.

## Mod sync (v23)

Mod files use a separate, generic layer and never enter Ludusavi save
backups. Commands are `gamesync mods sync`, `gamesync mods push`, `gamesync mods pull`,
`gamesync mods pull --dry-run`, `gamesync mods status`, and `gamesync mods
list`. The **Mod Sync** desktop button offers the same actions plus a
confirmation-gated **Force Pull** for deliberately choosing the peer. Mod roots
are device-local in `~/.local/share/gamesync/mods.json`, so install paths
may differ between Bazzite and Deck. StS2 is auto-detected from the STS2
manager config or common standalone/Steam locations; other games can be
added with `gamesync mods add "Game name" /path/to/mods`.

Mod freshness is content-based like saves: local and peer SHA-256 trees are
compared with `state/mod-ancestors.json`; two-sided edits stop as a conflict.
Pull downloads an immutable archive, checks its SHA-256, rejects unsafe tar
members, verifies every extracted file, creates a local tar.gz safety copy,
then replaces the mod directory and verifies it again. Close the game before
push or pull. Mod sync transfers files only; device-specific mod-manager
profiles/settings are not synchronized.

The daily **Sync Mods** button holds the shared suite lock and runs modsync →
`gamesync mods sync`. The latter performs folder-mod pull → push in one
process and one parallel remote-read wave. If pull reports a conflict or
first-sync ambiguity, it exits as **ACTION REQUIRED** and push is intentionally
not performed. An unchanged local fingerprint already published by this
machine skips the immutable object and manifest uploads. Folder-mod removal is handled by
`gamesync mods remove-item "<game>" "<top-level item>"`: it safety-archives
and quarantines the item, publishes the verified snapshot, and restores the
local item automatically if publication fails.

The user-facing cloud drop folder is `gamesync/Mods to install/`. The Mac
`megamods` launch agent identifies supported packages and routes Palworld
archives to `modsync/palworld/archives/` or normalized Slay the Spire 2
packages to `mod-inbox/slay-the-spire-2/`. On the next **Sync Mods** run,
`gamesync mods sync` installs queued StS2 packages into the configured local
mod root with a safety backup, publishes the verified whole-folder snapshot,
and only then moves the queue item to `added/`.

## Aligning a machine that is out of date

Normally automatic (see above). Only if the installed script predates v3
(no auto-update) or is missing, bootstrap manually — back up any old
`gs-push`/`gs-pull` first, then:

    rclone copyto mega:gamesync/tools/gamesync ~/.local/bin/gamesync
    chmod +x ~/.local/bin/gamesync
    gamesync update      # installs the full hash-verified bundle
    gamesync doctor

Then check CHANGELOG.md for any machine-specific actions (e.g. Ludusavi
`ignoredPaths` entries) not yet applied on this machine.

## Publishing a change (for agent sessions)

1. Edit the bundle files in `~/.local/bin` (gamesync, gamesync-gamemode,
   gs-push, gs-pull, modsync-ui, sync-mods-desktop, modsync); bump both
   `VERSION = N` in gamesync and `MS_VERSION=N` in modsync to the same number.
2. Run `gamesync release` — it compile-checks, uploads the whole bundle,
   writes release.json (SHA-256 per file), publishes the sibling modsync copy,
   and writes tools/VERSION last as the activation pointer, all with
   `--ignore-times` (Mega has no modtimes; same-size uploads are silently
   skipped otherwise). Runtime modsync never auto-publishes local changes.
3. Append a CHANGELOG.md entry: date, new version, what changed, and any
   manual per-machine actions (config edits, etc.). Upload it with
   `rclone copyto --ignore-times`.

## Hard rules

- Ludusavi does LOCAL backup/restore only (`--no-cloud-sync` everywhere);
  never re-enable Ludusavi Cloud.
- rclone does all network transfer; the remote is Mega (`mega:` remote).
- Restores must stay preview-gated (targets inside the local Proton prefix)
  and preceded by a tar.gz safety snapshot (`~/.local/share/gamesync/safety/`).
- OnlineFix games: the real save is `pfx/drive_c/users/Public/Documents/
  OnlineFix/<appid>/Saves`; the `steam/<id>` path is a mirror written on
  exit. Sync BOTH Ludusavi entries ("Game" and "Game (OnlineFix)").
- Only sync games in `games.list` — the user curates it; no auto-discovery,
  no native Steam games. Palworld saves are deliberately excluded because
  Steam Cloud owns them; modsync handles Palworld mods only.
- Proton prefixes differ per machine (StS2: Bazzite `2403590577`, Deck
  `2169378089`); the script translates via a temporary Ludusavi restore
  redirect written under `~/.local/share/gamesync/tmp` (the flatpak cannot
  see host /tmp).
