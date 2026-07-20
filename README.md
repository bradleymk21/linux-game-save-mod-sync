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

> **Scope, stated plainly.** This targets exactly two machines — a Steam Deck
> and a Bazzite desktop — paired through one MEGA account. That is deliberate,
> not a gap waiting to be filled:
>
> - Machine identity is resolved from the home directory name and accepts only
>   `deck` or `bazzite`; anything else exits immediately.
> - The freshness model stores one shared ancestor per game *per pair*, so a
>   third machine has nowhere to record its history.
> - MEGA exposes no modification times or hashes and permits duplicate
>   filenames, so byte-forced transfers and dedupe passes are wired in
>   throughout. On a backend with real hashes they would be waste, not safety.
>
> Published because the approach may be useful — particularly the content-based
> conflict model, which is not MEGA-specific. Read it as a worked example to
> adapt, not a tool to install.

## What's here

| Path | |
|---|---|
| `bin/gamesync` | The main tool (Python). Save push/pull, mod-folder sync, status, doctor, self-update, release publishing. |
| `bin/modsync` | Palworld mod acquisition and assembly (bash). |
| `bin/sync-mods-desktop` | One-click "Sync Mods" — runs modsync, then `gamesync mods sync`. |
| `bin/modsync-ui` | Mod-sync chooser dialog for desktop and Steam Game Mode. |
| `bin/gamesync-gamemode` | Runs a gamesync command and reports into a dialog (no terminal in Game Mode). |
| `bin/gs-push`, `bin/gs-pull` | Targets for the Steam "Save Push" / "Save Pull" shortcuts. |
| `docs/gamesync.md` | Full GameSync reference — remote layout, freshness model, daily use, hard rules. |
| `docs/modsync.md` | modsync reference — handlers, config format, skip lists. |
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

`gamesync mods sync` is the everyday command: a conflict-aware pull followed by
a push, in one process and one parallel batch of remote reads — MEGA charges a
several-second login per rclone invocation, so batching matters. If the pull
reports a conflict, it exits **ACTION REQUIRED** and the push is deliberately
never reached. `mods push`, `mods pull`, `mods status` and `mods list` remain
available individually.

**Updates.** Every run compares its own `VERSION` against the remote's. If the
remote is newer, the complete bundle is downloaded, checked against the SHA-256
hashes in `release.json`, syntax-checked, atomically installed, and the command
re-executes. Update one machine, run `gamesync release`, and the other aligns on
its next run.

## Which games does this work with?

Slay the Spire 2 and Palworld are the games this setup happens to be *configured
for* — not the games it is limited to. Nothing about save sync is game-specific,
and mod sync is configuration-driven. The further a game is from those two, the
more you set up by hand:

| Layer | Scope | To add a game |
|---|---|---|
| **Save sync** | Any game Ludusavi recognises | one command |
| **Mod-folder sync** (`gamesync mods`) | Any game whose mods are plain folders | one command, plus a hand-edit for the running-game guard |
| **modsync** | Any UE4SS/Workshop game, or any authority-push mirror | a small config file, no code |

### A game whose saves you want synced

```sh
gamesync games add "Hollow Knight"
gamesync games                        # ✓ = Ludusavi found it on this machine
```

That is the whole process. The name must match Ludusavi's exactly, and the list
is shared through the remote so you add it on one machine only. The two Slay the
Spire 2 entries in `bin/gamesync` are seed values used when no list exists
anywhere yet — remove them with `gamesync games remove` once you have your own.
The prefix translation that makes a Deck save restore correctly on the desktop is
a generic rule over `…/compatdata/<id>/pfx/`, not a per-game table.

Two things to leave out: games whose saves Steam Cloud already handles (that is
why Palworld's saves are excluded), and anything not in the list — there is no
auto-discovery by design.

### A game whose mod folder you want synced

```sh
gamesync mods add "Hollow Knight" ~/path/to/Mods
```

Fingerprinting, conflict detection, safety archives and `mods remove-item` are
all game-agnostic and work immediately.

> ⚠️ **Set a process match, or the "close the game first" guard does nothing.**
> `mods add` stores an empty `process_match`, and an empty value makes the
> running-game check pass unconditionally.
>
> This matters more than it sounds. Two Palworld crashes were traced to mod
> files being replaced while the game had them loaded — in one case the game
> died 13 seconds after the swap, with an access violation consistent with a
> corrupted live pointer. `modsync` got a hardened, unconditional guard in
> response; the `gamesync mods` folder layer still relies on this field.
>
> Slay the Spire 2 gets its process name filled in automatically. For anything
> else, edit `~/.local/share/gamesync/mods.json` and set the executable
> Proton runs:
>
> ```json
> { "Hollow Knight": { "path": "/home/deck/…/Mods",
>                      "process_match": "hollow_knight.exe" } }
> ```

Slay the Spire 2 also gets mod-root auto-detection and a cloud install queue
(drop a package in the MEGA inbox, it installs on next sync). Both are specific
to that game; other games use the manual `mods add` path above.

### A game modsync should assemble

Create `modsync/games/<game>.conf` on the remote — no code changes. Only these
keys are accepted, and they are parsed as data, never sourced as shell:

| Key | Meaning |
|---|---|
| `HANDLER` | `ue4ss_workshop` or `folder_mirror` |
| `GAME_DIR` | Absolute path to the game install |
| `APPID` | Steam app ID (`ue4ss_workshop`) |
| `PROJ` | Unreal project name, e.g. `Pal` (`ue4ss_workshop`) |
| `MIRROR_DIRS` | Space-separated dirs relative to `GAME_DIR` (`folder_mirror`) |
| `AUTHORITY` | Machine whose copy wins, deletions included (`folder_mirror`) |

`folder_mirror` is fully generic. `ue4ss_workshop` works for any Unreal game
using UE4SS plus Steam Workshop — Workshop mirroring, skip lists and the loader
install are all parameterised. The one Palworld-specific piece is the drop-box
archive normaliser, which recognises Palworld zip layouts and writes to a
hardcoded `palworld/archives/` path; a second UE4SS game would mirror Workshop
items correctly but need work before Nexus zips flowed through the inbox.

Put a game in `gamesync mods` **or** `modsync`, never both — one syncs installed
folders between machines, the other rebuilds them from upstream sources on each
machine, and running both over one folder means they fight.

## Requirements

| | |
|---|---|
| **OS** | Linux. Built for Bazzite (desktop) and SteamOS (Steam Deck). |
| **Python** | 3.10 or newer — the code uses `X \| None` annotations. |
| **bash** | 4+ for `modsync` and the wrappers. |
| **[rclone](https://rclone.org/)** | Configured with a MEGA remote. |
| **[Ludusavi](https://github.com/mtkennerly/ludusavi)** | Installed **as a flatpak** (`com.github.mtkennerly.ludusavi`). The tools invoke it via `flatpak run` and read its config from `~/.var/app/`, so a native build will not be found. |
| **flatpak** | Required — it is how Ludusavi is called. |
| **zenity** or **kdialog** | Only for the desktop / Game Mode dialogs. In Game Mode zenity often cannot open a window, so having kdialog too is worthwhile. |
| **MEGA account** | Free tier is fine. Shared by both machines. |

## Install

Do this on **each** gaming machine. Steps 1–6 are required; 7–9 are optional
conveniences.

### 1. Install the dependencies

```sh
flatpak install -y flathub com.github.mtkennerly.ludusavi
# rclone: use your distro's package, or the official installer:
curl https://rclone.org/install.sh | sudo bash
```

On Bazzite/SteamOS the base image is immutable, so `brew install rclone` or the
rclone installer into `~/.local/bin` are both fine — `gamesync` looks for
rclone in `PATH`, `~/.local/bin`, the linuxbrew prefixes and `/usr/bin`.

Make sure `~/.local/bin` is on your `PATH`:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && . ~/.bashrc
```

### 2. Configure the MEGA remote

The remote **must be named `mega`** unless you override `GAMESYNC_REMOTE`
(see the environment table below):

```sh
rclone config create mega mega user "YOUR-MEGA-EMAIL" pass "YOUR-MEGA-PASSWORD"
rclone mkdir mega:gamesync
rclone lsf mega:                 # should list gamesync/
```

`rclone config create` obscures the password as it stores it. The credential
lives only in `~/.config/rclone/rclone.conf` — never in this repo or on the
remote.

### 3. Configure Ludusavi

Launch Ludusavi once so it writes its config, then close it and confirm two
things in `~/.var/app/com.github.mtkennerly.ludusavi/config/ludusavi/config.yaml`:

- `synchronize: false` — **Ludusavi Cloud must stay off.** GameSync passes
  `--no-cloud-sync` everywhere and rclone owns all network transfer. Two cloud
  layers fighting over the same saves is exactly the corruption this avoids.
- a `redirects:` key exists (an empty list is fine). `pull` needs it in order to
  write a temporary restore redirect that translates the peer's Proton prefix
  and home directory into this machine's paths.

`gamesync doctor` checks both.

### 4. Install the tools

```sh
git clone https://github.com/bradleymk21/linux-game-save-mod-sync.git
cd linux-game-save-mod-sync
mkdir -p ~/.local/bin && install -m755 bin/* ~/.local/bin/
```

All seven files must land together — `gamesync` treats them as one versioned
bundle and will refuse to publish a release if any is missing.

### 5. Tell GameSync which machine this is

**This is the step people trip on.** GameSync identifies each machine from the
*home directory name*: `deck` → `steamdeck`, `bazzite` → `bazzite`. On a stock
Steam Deck and a stock Bazzite install this just works. On any other username
every command exits immediately with `unknown machine`.

If your username is something else, export the identity — one machine must be
`steamdeck` and the other `bazzite`, since each syncs against the other as its
peer:

```sh
echo 'export GAMESYNC_MACHINE=steamdeck' >> ~/.bashrc && . ~/.bashrc
```

> **Caveat:** Steam launches Game Mode shortcuts with a minimal environment and
> does not read your shell profile, so an exported `GAMESYNC_MACHINE` will not
> reach the Save Push / Save Pull buttons. If you need those on a non-standard
> username, edit the `MACHINES` map near the top of `bin/gamesync` and publish
> it with `gamesync release` — a plain local edit gets overwritten the next time
> the machine self-updates from the remote.

### 6. Verify

```sh
gamesync doctor
```

It checks machine identity, flatpak, rclone, the modsync install, the two
Ludusavi config settings, remote reachability and MEGA free space — then prints
`✓ GameSync is ready` and exits 0, or lists what failed and exits 1. Fix
anything marked `✗` before syncing. `doctor` also pulls a newer release if the
remote has one.

### 7. Curate the game list

The list is shared between machines through the remote, so you only add a game
once. Names must match Ludusavi's names exactly:

```sh
gamesync games add "Slay the Spire 2"
gamesync games                       # show the current list
```

Only listed games are ever touched — there is no auto-discovery. Games whose
saves Steam Cloud already owns should be left out.

### 8. Register mod folders (optional)

Mod roots are **device-local**, because install paths differ between machines:

```sh
gamesync mods add "Slay the Spire 2" ~/path/to/mods
gamesync mods list
gamesync mods sync               # pull then push, conflict-aware
```

Slay the Spire 2 is auto-detected from its mod-manager config or the common
install locations, so you often need not add it by hand.

**Close the game before syncing mods.** Replacing files a game has already
loaded can crash it — not theoretical, it is why the running-game guard exists.
See the process-match warning under
[A game whose mod folder you want synced](#a-game-whose-mod-folder-you-want-synced).

### 9. Buttons and Steam shortcuts (optional)

```sh
gamesync mods install-button     # "Mod Sync" entry in the app menu
```

The one-click **Sync Mods** desktop entry is installed automatically when the
bundle updates. For Game Mode, add `~/.local/bin/gs-push` and
`~/.local/bin/gs-pull` as non-Steam games and name them **Save Push** and
**Save Pull**; each runs the matching command and reports into a dialog.

### Then the second machine

Repeat steps 1–6 on the other machine, pointing it at the same MEGA account and
giving it the *other* identity. The game list downloads itself, so step 7 is not
repeated.

First sync of a game that already has saves on both sides is genuinely
ambiguous — there is no shared history yet — so GameSync stops and asks rather
than guessing. Seed it by pushing from whichever machine holds the save you want
to keep:

```sh
gamesync push          # on the machine with the good save
gamesync pull          # on the other
```

After that, the daily loop is `push` when you stop playing, `pull` before you
start on the other machine.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `GAMESYNC_MACHINE` | from home dir name | Force identity: `steamdeck` or `bazzite`. |
| `GAMESYNC_REMOTE` | `mega:gamesync` | Use a different rclone remote or path. |
| `GAMESYNC_MODS_CONFIG` | `~/.local/share/gamesync/mods.json` | Alternate mod-root config. |
| `GAMESYNC_GAMEMODE` | unset | Set by the wrapper to suppress terminal redraws. |
| `SYNC_MODS_UI` | auto | Force `zenity`, `kdialog` or `terminal` (testing). |

### Where things live

| Path | |
|---|---|
| `~/.local/bin/` | the seven bundle files |
| `~/.local/share/gamesync/logs/` | one log per run |
| `~/.local/share/gamesync/safety/` | tar.gz safety copies taken before any overwrite |
| `~/.local/share/gamesync/games.list` | local cache of the shared game list |
| `~/.local/share/gamesync/mods.json` | device-local mod roots |
| `~/.config/modsync/` | modsync configs and last-run log |

### Troubleshooting

| Symptom | Cause |
|---|---|
| `unknown machine (home user '…')` | Step 5 — identity not resolvable. |
| `Remote reachable ✗` | Remote not named `mega`, or wrong credentials. |
| `Ludusavi config ✗` | Ludusavi not run once yet, or installed natively rather than as a flatpak. |
| Exit code 2, **ACTION REQUIRED** | Not an error — a conflict or an unseeded first sync. Resolve deliberately; `--force` takes the peer. |
| `another gamesync instance is already running` | The lock is held; two Game Mode presses cannot race. |
| Sync commands do nothing new | A machine is behind; any command self-updates first. Run `gamesync update` to force it. |

See [docs/gamesync.md](docs/gamesync.md) for the remote layout, the full command
set and the release/publishing workflow.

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

**What the update mechanism does and does not protect against.** Every run
compares its version against the remote and, if the remote is higher,
downloads and executes the new bundle. The SHA-256 check is against
`release.json`, which lives in the same remote folder as the files it
describes. So it protects against a truncated or corrupted download — not
against anyone who can write to that folder, since they would control both the
files and the hashes. The remote is the trust root. That is a reasonable trade
for a private pair of machines sharing one account; it would not be for a
shared or public remote. Anyone adapting this should know which of those they
are building.

## License

GPLv3 — see [LICENSE](LICENSE).
