# GameSync from a Mac — cheat sheet

Built July 2026. Full docs live at `mega:gamesync/tools/README.md` and
`CHANGELOG.md` (append-only coordination log — newest entries at the BOTTOM).

## What this is
- Two gaming machines — Steam Deck (`steamdeck`) and Bazzite desktop
  (`bazzite`) — sync game SAVES and MODS through one MEGA account.
- The Mac is a third station: it uploads mods and inspects state. It does
  NOT run save sync (that needs Ludusavi + the games, which live on the
  gaming machines only).
- Saves: Ludusavi local backup + rclone + Mega (`gamesync push` / `pull`
  on the gaming machines). Slay the Spire 2 mods: `gamesync mods`
  (installed-folder sync). Palworld mods: `modsync` (assembled from a
  Steam-Workshop mirror + Nexus zips + UE4SS). The "Sync Mods" button on
  the gaming machines runs everything at once.

## One-time Mac setup
```
brew install rclone
rclone config create mega mega user "YOUR-MEGA-EMAIL" pass "YOUR-MEGA-PASSWORD"
rclone lsf mega:gamesync        # should list: tools/ state/ modsync/ ...
```
(`config create` obscures the password automatically. Never commit or
paste the password anywhere permanent.)

## Remote layout (mega:gamesync/…)
| Path | What it is |
|---|---|
| `tools/` | seven-file GameSync/modsync bundle, `release.json`, `VERSION`, runbooks |
| `tools/megamods` | canonical Mac cloud-inbox scanner script |
| `state/` | sync history (ancestors.json etc.) — hands off |
| `steamdeck/saves`, `bazzite/saves` | live save sets — hands off |
| `snapshots/<machine>/` | save history, 10 newest per machine |
| `games.list` | manual allowlist of synced games |
| `modsync/` | modsync tool + its README, `games/<game>.conf` |
| `Mods to install/` | **USER MOD INBOX** — drop supported archives here |
| `mod-inbox/slay-the-spire-2/` | validated StS2 install queue — scanner managed |
| `modsync/palworld/archives/` | **MOD DROP-BOX — upload zips here** |
| `modsync/palworld/workshop/` | mirrored Steam Workshop items |

## Everyday: upload a supported mod
Drag the archive into the MEGA web app → `gamesync/Mods to install/`, or:
```
rclone copyto ~/Downloads/SomeMod.zip "mega:gamesync/Mods to install/SomeMod.zip"
```
The Mac scanner runs every five minutes, identifies the game, normalizes the
package, and routes it to the correct installer. Then click **Sync Mods** on
either Deck/Bazzite; that machine installs and publishes it, and the other
machine receives it on its next **Sync Mods** run.

- Palworld accepted layouts (top level): `Pal/…`, `LogicMods/…`, `Paks/…`,
  `~mods/…`, `PalSchema/…`, `Mods/<Name>/…`, `<Name>/Scripts/main.lua`,
  `Scripts/…`.
- Slay the Spire 2 packages are detected from a JSON manifest plus matching
  `.dll`/`.pck` files, then normalized into a named mod folder.
- Unknown or incomplete packages move to `Mods to install/not-recognised/`
  and are recorded in `~/.config/megamods/last-scan.log`.
- **Updates**: keep Nexus-style names (`ModName-id-version-….zip`). The
  newest upload with the same name-prefix (up to the first `-<digit>`)
  automatically retires the older zip everywhere and clean-replaces
  script-mod folders.

## Read-only inspection from the Mac
```
rclone cat mega:gamesync/tools/CHANGELOG.md | tail -80   # recent history
rclone cat mega:gamesync/state/steamdeck.json            # last Deck sync
rclone cat mega:gamesync/state/bazzite.json              # last Bazzite sync
rclone lsf mega:gamesync/snapshots/steamdeck/            # save snapshots
rclone lsl mega:gamesync/modsync/palworld/archives/      # current mod set
```

## House rules
1. `tools/README.md` is the entry point — read it before changing anything
   shared. Every suite change: bump GameSync `VERSION` and modsync
   `MS_VERSION` together, install the complete seven-file bundle in
   `~/.local/bin`, run `gamesync release`, then APPEND a changelog entry
   (never rewrite old ones).
2. Mega stores no modtimes → rclone compares by SIZE only. Uploading a
   changed same-size file silently no-ops — always use
   `rclone copyto --ignore-times` for small/state files.
3. Mega allows DUPLICATE filenames. If `rclone cat` returns stale data:
   `rclone dedupe --dedupe-mode newest mega:gamesync/<dir>`
4. Never write into `steamdeck/`, `bazzite/`, `state/`, `snapshots/` from
   the Mac — saves logic runs only on the gaming machines.
5. Palworld saves are deliberately EXCLUDED from GameSync because Steam Cloud
   owns this native Steam game's saves. The games list is a manual allowlist.
6. If the Mega password is ever rotated, update it on EVERY machine
   (Deck, Bazzite, Mac):
   `rclone config update mega pass "NEW-PASSWORD" --obscure`

## Troubleshooting pointers (on the gaming machines)
- Palworld mod not loading → check
  `…/Palworld/Pal/Binaries/Win64/ue4ss/UE4SS.log`;
  `ModClass for 'X' is not valid` = mod broken by a game update →
  skip-list it (`modsync` skip lists auto-unskip when the author updates).
- modsync last run: `~/.config/modsync/last-sync.log`
- Sync Mods button log: `~/.local/share/gamesync/logs/sync-mods-last.log`
- Save-sync safety tars + misc backups: `~/.local/share/gamesync/safety/`
