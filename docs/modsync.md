# modsync — mod ACQUISITION & INSTALL for games whose modding is broken on Linux

`modsync` gets mods INTO a game when normal channels don't work under
Proton — currently Palworld (broken Steam Workshop integration + UE4SS +
Nexus zips). It shares its sources (archives, skip lists, loader DLL) across
machines via this remote (`mega:gamesync/modsync/`).

The user-facing upload entry point is `mega:gamesync/Mods to install/`. Each
gaming machine scans it on every sync and identifies supported packages:
Palworld archives are routed here to `palworld/archives/`, while Slay the Spire
2 packages go to GameSync's separate `mod-inbox/slay-the-spire-2/` install
queue. Archives in formats the scanner does not handle (`.pck`/Godot packages,
`.rar`/`.7z`, and zips whose layout is not recognised) are left in place rather
than guessed at. Direct uploads to `palworld/archives/` remain supported for
advanced use.

**Division of labour — do not double-handle:** `gamesync mods` (see
`mega:gamesync/tools/README.md`, v8) owns cross-machine syncing of installed
mod FOLDERS (StS2 etc., conflict-aware). modsync owns games where the mods
must be assembled from workshop/Nexus sources on each machine. A game should
be in ONE of the two, never both. Saves are gamesync's, never modsync's.

## Layout

- `modsync` — the tool. It is part of GameSync's complete release bundle.
  Updates are SHA-256-verified against `tools/release.json`, syntax-checked,
  and atomically installed; runtime copies never publish themselves.
- `VERSION` — integer used for the above.
- `games/<game>.conf` — per-game config, cloud-authoritative, auto-pulled to
  `~/.config/modsync/games/` on every run. Per-machine overrides (e.g. a
  different GAME_DIR) go in `~/.config/modsync/local/<game>.conf` (not synced).
  Both are parsed as a strict allowlist of data keys, never sourced as shell.
- `<game>/…` — per-game shared data (archives, skip lists, mirrors).

## Handlers

- `ue4ss_workshop` (palworld): mirrors Steam Workshop items into the game
  (workshop integration is broken on Linux/Proton), installs Nexus zips
  dropped in ~/Downloads on any machine (shared via `<game>/archives/`),
  maintains skip lists for known-broken uploads (`skip.list` =
  `<workshopid>:<timeupdated>`, auto-unskips on author update;
  `enabled.list` = user-approved Workshop IDs that override a versioned
  compatibility skip; `dl-skip.list` = archive-name substrings), copies
  LogicMods `.pak` and companion `.modconfig.json` files, shares the UE4SS proxy
  `dwmapi.dll`, prunes unsubscribed mods. Conf: APPID, PROJ, GAME_DIR.
- `folder_mirror`: mods are plain folders; AUTHORITY machine pushes exact
  state (deletions included), others pull. Conf: GAME_DIR, MIRROR_DIRS,
  AUTHORITY. Currently UNUSED — prefer `gamesync mods` for such games; this
  exists only for a future case gamesync mods can't cover.

## Machine setup (one time per machine)

1. Run `gamesync update`; the complete verified bundle installs modsync and
   the Sync Mods launchers. For a machine missing GameSync entirely, use the
   bootstrap procedure in `mega:gamesync/tools/README.md`.
2. Palworld does **not** sync on every launch. Its Steam launch options are
   only `WINEDLLOVERRIDES="dwmapi=n,b" %command%` for UE4SS injection.
   Run **Sync Mods** manually with the game closed when mods need refreshing.
3. If a game's install path differs on this machine, write
   `GAME_DIR="/actual/path"` to `~/.config/modsync/local/<game>.conf`.
4. Run `modsync` once and read `~/.config/modsync/last-sync.log`.
5. **Sync Mods** is installed automatically to the Desktop and app menu. It
   holds the shared suite lock, runs modsync → `gamesync mods sync`, and
   deliberately stops before push when pull reports **ACTION REQUIRED**.

Normal modsync runs share GameSync's lock and refuse to modify Palworld while
its Steam app is running. v22 detects the Steam systemd app scope and falls
back through process environment, command line/app id, install path, and
executable name checks; launch-wrapper mode is not exempt. If a legacy wrapper
cannot acquire the lock, it starts the game with the previous installed set
instead of racing file changes. Cloud and local archives use safe-path and
symlink validation before extraction.

## Adding a game

First ask: is it just a mod folder to keep in sync? Then use
`gamesync mods add` instead. Only if mods must be ASSEMBLED from sources
(workshop mirroring, zip installs, loader injection) does it belong here:
drop a `games/<game>.conf` (any machine; it propagates). If no handler fits,
the tool needs a new handler — the only per-game "code" cost.

## Diagnosing

- `~/.config/modsync/last-sync.log` — last run, per game.
- Palworld mod load check: `Pal/Binaries/Win64/ue4ss/UE4SS.log`;
  "ModClass for 'X' is not valid" = pre-1.0 mod rejected by the game.
- Explicitly run a subscribed Workshop upload despite a compatibility skip:
  `modsync enable palworld workshop:<id>`. A user removal (`blocked.list`)
  still wins; the override is shared with all machines.

## Changelog

- v23 (2026-07-19, Deck): suite performance release. The one-click wrapper
  uses `gamesync mods sync`, which combines conflict-aware folder pull/push,
  fetches decision files in parallel, checks this machine's published
  fingerprint before uploading, performs inbox dedupe only when duplicates
  are actually present, and publishes one final heartbeat.
- v22 (2026-07-19, Deck): fixed the Palworld-running guard after two crashes
  during live mod replacement. Detection now uses the active Steam systemd
  scope plus process environment, app-id command line, install path, and
  executable-name fallbacks. Launch-wrapper mode no longer bypasses the
  guard. Palworld is configured for manual Sync Mods, not launch-time sync.
- v16 (2026-07-17): suite-version alignment for the
  GameSync fresh-home bootstrap hotfix; modsync behavior is unchanged from
  v15.
- v15 (2026-07-17): joined the seven-file
  hash-verified GameSync release bundle; atomic verified self-update; no
  runtime auto-publish; shared suite lock and Palworld running guard; strict
  non-executable game config parser; safe ZIP member validation; accurate
  non-zero failure propagation; and forced transfers where MEGA's lack of
  hashes/modtimes could otherwise miss equal-sized changes.
- v13 (2026-07-15, Bazzite): added shared `enabled.list` and
  `modsync enable <game> workshop:<id>` for explicit user overrides of an
  exact-version compatibility skip. Workshop LogicMods installation now
  includes companion `.modconfig.json` files instead of copying only PAKs.
  Paldar 3626993007 is the first explicit override: its shipped config already
  has `Enable mod` set true, but the upload is still marked incompatible with
  Palworld 1.0 and may be rejected or crash at runtime.
- v1 (2026-07-10, Bazzite): unified tool replacing palworld-mod-sync.sh
  (kept as a shim). Handler ue4ss_workshop (palworld). 1.0-broken Palworld
  mods skip-listed: Paldar, Pal Analyzer (all known uploads). An sts2
  folder_mirror config existed for ~1h same day and was removed once we
  found gamesync mods (v8) already owns StS2 — see tools/CHANGELOG.md.
- v1 addendum (2026-07-10, Bazzite): added `sync-mods-desktop` (this remote)
  — one-click bidirectional sync of everything: modsync + gamesync mods
  pull + push with a zenity/kdialog report. User's preferred model over
  launch-option hooks; conflicts stop safely (resolve via Mod Sync
  force-pull).
- v2 (2026-07-10, Deck): fix machine detection on SteamOS — the Deck has no
  `hostname` binary, so MS_MACHINE resolved empty (would break
  folder_mirror AUTHORITY matching). Now falls back to `uname -n`.
- v2 addendum (2026-07-10, Deck): `sync-mods-desktop` now shows a LIVE
  progress window while working (zenity --progress pulsate showing the
  newest log line; kdialog+qdbus fallback) before the final report.
  NO AUTO-UPDATE for this file — re-fetch on the other machine:
  `rclone copyto mega:gamesync/modsync/sync-mods-desktop ~/.local/bin/sync-mods-desktop`
- v3 (2026-07-10, Deck): workshop cloud mirror for ue4ss_workshop — a
  machine whose Steam has downloaded the subscribed items `rclone sync`s
  them (plus the appworkshop acf, needed for skip-list timeupdated keys) to
  `<game>/workshop`; a machine without a local workshop dir uses the mirror
  as WS_DIR. Fixes machines where Steam never fetches workshop content
  (the Deck launched Palworld and still got nothing).
- v4 (2026-07-10, Deck): Mega duplicate-filename self-heal — repeated small
  uploads had left 4× skip.list / 3× dl-skip.list nodes (Mega permits
  duplicate names; `rclone cat` then returns an arbitrary copy). Handler now
  runs `rclone dedupe --dedupe-mode newest` on the game dir before reading
  the skip lists. Existing duplicates were cleaned manually the same day.
  gamesync's state/ and tools/ were checked — no duplicates there.
- v5 (2026-07-10, Deck): WS_DIR/ACF are now derived from GAME_DIR's Steam
  LIBRARY (`<lib>/steamapps/workshop/...`), falling back to the home
  library. Root cause of "workshop never downloads" on the Deck: the game
  is an SD-CARD install — Steam had downloaded all items to the SD
  library while modsync watched the home one. Deck sets GAME_DIR via
  `local/palworld.conf`; the stale home-library Palworld skeleton was
  archived to gamesync safety/ and removed. Deck published the workshop
  mirror (8 items incl. the UE4SS loader).
- v6 (2026-07-11, Deck): dwmapi.dll proxy is now CLOUD-AUTHORITATIVE
  (pull replaces a size-mismatched local copy; upload only seeds an empty
  cloud). Root cause of "mods still not loading" on the Deck: the SD
  install had a Feb-2024 old-layout proxy (58368 B) that fails silently
  with the new ue4ss/ layout, and v1–v5 blind-uploaded it over the good
  71680 B proxy on the cloud. Cloud repaired with the modern proxy
  (extracted from UE4SS_v3.0.1-1009-gc2ac2464.zip; matches Bazzite's).
  Old proxy kept at gamesync safety/dwmapi-old-2024.dll.bak.
- v7 (2026-07-13, Deck): two more Nexus zip layouts install — `Mods/<Name>/…`
  at zip root, and folder-wrapped lua mods (`<Name>/Scripts/main.lua`).
  Proven with user uploads straight into `palworld/archives/` from a PC via
  the MEGA web app (FullSphereSummon, SkipFastTravelConfirm) — the archives
  folder is the official drop-box for new mods from any machine.
- v14 (2026-07-17, Deck): the gaming machines process the cloud inbox
  `gamesync/Mods to install/` themselves on every sync. Conservative split:
  plain-zip Palworld layouts — incl. bare PalSchema folders, root LogicMods
  pak+modconfig, loose root paks, lowercase scripts/ — are normalized and
  published to palworld/archives (original → added/); .pck/Godot packages,
  rar/7z, and odd-but-modlike zips are LEFT in the inbox rather than guessed
  at; clearly-not-a-mod zips → not-recognised/. When more than one machine
  scans, the moveto of the original is the commit — whoever runs first wins.
  Env: MS_INBOX overrides the inbox path (testing).
