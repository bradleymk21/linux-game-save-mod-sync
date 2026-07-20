#!/usr/bin/env python3
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from importlib.machinery import SourceFileLoader
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent / "bin"


SUITE_VERSION = 24


def load_gamesync():
    os.environ["GAMESYNC_MACHINE"] = "steamdeck"
    loader = SourceFileLoader("gamesync_under_test", str(ROOT / "gamesync"))
    spec = importlib.util.spec_from_loader("gamesync_under_test", loader)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GameSyncTests(unittest.TestCase):
    def test_mod_conflict_exits_action_required(self):
        gs = load_gamesync()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "mods"
            root.mkdir()
            (root / "local.txt").write_text("local")
            entry = {"path": str(root), "process_match": ""}
            peer = {
                "schema": 1,
                "game": "Test Game",
                "slug": "test-game",
                "machine": "bazzite",
                "fingerprint": "peer-fingerprint",
                "archive": "objects/peer.tar.gz",
                "archive_sha256": "unused",
                "files": {"peer.txt": {"sha256": "abc", "size": 1}},
            }
            heartbeat = {}
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "load_mod_roots",
                                  return_value={"Test Game": entry}),
                mock.patch.object(gs, "fetch_mod_ancestors", return_value={}),
                mock.patch.object(gs, "remote_mod_manifest", return_value=peer),
                mock.patch.object(gs, "mod_root_busy", return_value=None),
                mock.patch.object(gs, "report_state",
                                  side_effect=lambda command, extra: heartbeat.update(extra)),
                mock.patch.object(gs, "notify"),
            ):
                with self.assertRaises(SystemExit) as raised:
                    gs.cmd_mods_pull()
            self.assertEqual(raised.exception.code, gs.ACTION_REQUIRED)
            self.assertEqual(heartbeat["action_required"], ["Test Game"])

    def test_transactional_remove_rolls_back_failed_publish(self):
        gs = load_gamesync()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "mods"
            item = root / "ExampleMod"
            item.mkdir(parents=True)
            (item / "mod.dll").write_text("payload")
            entry = {"path": str(root), "process_match": ""}
            gs.MOD_SAFETY = base / "safety"
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "load_mod_roots",
                                  return_value={"Test Game": entry}),
                mock.patch.object(gs, "mod_root_busy", return_value=None),
                mock.patch.object(gs, "push_mod_root", return_value="failed"),
                mock.patch.object(gs, "notify"),
            ):
                with self.assertRaises(SystemExit) as raised:
                    gs.cmd_mods_remove_item("Test Game", "ExampleMod")
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual((item / "mod.dll").read_text(), "payload")
            self.assertEqual(len(list(gs.MOD_SAFETY.glob("*.tar.gz"))), 1)

    def test_one_click_stops_before_push_on_action_required(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            bindir = home / ".local/bin"
            bindir.mkdir(parents=True)
            calls = home / "calls.jsonl"
            (bindir / "flock").write_text("#!/bin/sh\nexit 0\n")
            (bindir / "modsync").write_text("#!/bin/sh\nexit 0\n")
            (bindir / "gamesync").write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' \"$*\" >>'{calls}'\n"
                "if [ \"$1 $2\" = 'mods sync' ]; then exit 2; fi\n"
                "exit 0\n"
            )
            for path in bindir.iterdir():
                path.chmod(0o755)
            env = dict(
                os.environ,
                HOME=str(home),
                SYNC_MODS_UI="none",
                PATH=f"{bindir}:/usr/bin:/bin",
            )
            proc = subprocess.run(
                ["bash", str(ROOT / "sync-mods-desktop")],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            recorded = calls.read_text().splitlines()
            # v23 replaced the separate pull/push pair with one conflict-aware
            # `mods sync`; the push must still never be reached.
            self.assertEqual(recorded, ["mods sync"])
            self.assertNotIn("mods push", recorded)

    def test_mods_sync_does_not_push_after_action_required(self):
        """The stop-before-push guarantee now lives inside cmd_mods_sync."""
        gs = load_gamesync()
        entry = {"path": "/nonexistent", "process_match": ""}
        with (
            mock.patch.object(gs, "start_log"),
            mock.patch.object(gs, "load_mod_roots",
                              return_value={"Test Game": entry}),
            mock.patch.object(gs, "fetch_mod_ancestors", return_value={}),
            mock.patch.object(gs, "remote_mod_manifest", return_value=None),
            mock.patch.object(gs, "remote_mod_inbox", return_value=("", [])),
            mock.patch.object(gs, "cmd_mods_pull",
                              side_effect=SystemExit(gs.ACTION_REQUIRED)),
            mock.patch.object(gs, "cmd_mods_push") as push,
            mock.patch.object(gs, "report_state"),
            mock.patch.object(gs, "notify"),
        ):
            with self.assertRaises(SystemExit) as raised:
                gs.cmd_mods_sync()
        self.assertEqual(raised.exception.code, gs.ACTION_REQUIRED)
        push.assert_not_called()

    def _fake_bindir(self, home: Path, ms_version: int):
        """A complete bundle on disk, as cmd_release expects to find one."""
        bindir = home / ".local/bin"
        bindir.mkdir(parents=True)
        for name in ("gamesync", "gamesync-gamemode", "gs-push", "gs-pull",
                     "modsync-ui", "sync-mods-desktop"):
            (bindir / name).write_text(f"# {name}\n")
        (bindir / "modsync").write_text(f"#!/bin/bash\nMS_VERSION={ms_version}\n")
        return bindir

    def test_release_refuses_when_machine_is_behind_remote(self):
        """A higher VERSION on a stale bundle must not republish old code.

        Reproduces the real near-miss: a station sitting on v16 that bumps its
        version and publishes, silently reverting everything released since.
        """
        gs = load_gamesync()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            self._fake_bindir(home, ms_version=gs.VERSION)
            gs.HOME = home
            gs.INSTALLED_RELEASE = home / "installed-release.json"
            gs.record_installed_release(16)
            self.assertEqual(gs.installed_release_version(), 16)
            messages = []
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "ensure_dirs"),
                mock.patch.object(gs, "notify"),
                mock.patch.object(gs, "out", side_effect=messages.append),
                mock.patch.object(gs, "log"),
                mock.patch.object(gs, "subprocess") as sub,
            ):
                # py_compile succeeds; `rclone cat tools/VERSION` reports 23.
                sub.run.return_value = mock.Mock(
                    returncode=0, stdout="23\n", stderr="")
                with self.assertRaises(SystemExit) as raised:
                    gs.cmd_release()
        self.assertEqual(raised.exception.code, 1)
        said = " ".join(messages)
        # It must stop for the right reason, and never upload anything.
        self.assertIn("last installed v16", said)
        self.assertIn("behind, not ahead", said)
        for call in sub.run.call_args_list:
            self.assertNotIn("copyto", call.args[0])

    def test_release_proceeds_when_bundle_is_current(self):
        """The staleness guard must not block a legitimate release."""
        gs = load_gamesync()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            bindir = self._fake_bindir(home, ms_version=gs.VERSION)
            gs.HOME = home
            gs.INSTALLED_RELEASE = home / "installed-release.json"
            # ensure_dirs is mocked out below, so give cmd_release a scratch
            # directory of its own rather than depending on one existing under
            # the real ~/.local/share.
            gs.TMP = home / "tmp"
            gs.TMP.mkdir()
            gs.record_installed_release(23)          # current with the remote
            published = {name: gs.sha256_file(bindir / name)
                         for name in gs.BUNDLE_FILES}
            published["gamesync"] = "differs-because-this-is-the-edit"
            messages = []
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "ensure_dirs"),
                mock.patch.object(gs, "notify"),
                mock.patch.object(gs, "out", side_effect=messages.append),
                mock.patch.object(gs, "log"),
                mock.patch.object(gs, "remote_release_hashes",
                                  return_value=published),
                mock.patch.object(gs, "record_installed_release"),
                mock.patch.object(gs, "subprocess") as sub,
            ):
                sub.run.return_value = mock.Mock(
                    returncode=0, stdout="23\n", stderr="")
                gs.cmd_release()
        said = " ".join(messages)
        self.assertIn("1 of 7 bundle files differ", said)
        self.assertIn("Published release v24", said)

    def test_mods_add_records_and_warns_about_process_match(self):
        gs = load_gamesync()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "mods"
            root.mkdir()
            saved = {}
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "load_mod_roots", return_value={}),
                mock.patch.object(gs, "save_mod_roots",
                                  side_effect=saved.update),
                mock.patch.object(gs, "out") as out,
            ):
                gs.cmd_mods(["add", "Test Game", str(root),
                             "--process", "TestGame.exe"])
            self.assertEqual(saved["Test Game"]["process_match"],
                             "TestGame.exe")
            printed = " ".join(str(c.args[0]) for c in out.call_args_list)
            self.assertNotIn("no process match set", printed)

            saved.clear()
            with (
                mock.patch.object(gs, "start_log"),
                mock.patch.object(gs, "load_mod_roots", return_value={}),
                mock.patch.object(gs, "save_mod_roots",
                                  side_effect=saved.update),
                mock.patch.object(gs, "out") as out,
            ):
                gs.cmd_mods(["add", "Test Game", str(root)])
            self.assertEqual(saved["Test Game"]["process_match"], "")
            printed = " ".join(str(c.args[0]) for c in out.call_args_list)
            self.assertIn("no process match set", printed)

    def test_update_is_permitted_on_an_unrecognised_machine(self):
        """The publishing station must be able to keep itself current."""
        source = (ROOT / "gamesync").read_text()
        self.assertIn(
            'if MACHINE is None and args[:1] not in (["release"], ["update"]):',
            source)

    def test_python_version_floor_is_stated(self):
        source = (ROOT / "gamesync").read_text()
        self.assertIn("if sys.version_info < (3, 10):", source)
        # The guard must precede the first PEP 604 annotation it protects.
        self.assertLess(source.index("sys.version_info < (3, 10)"),
                        source.index("-> Path | None"))

    def test_release_versions_and_forced_save_transfers(self):
        source = (ROOT / "gamesync").read_text()
        modsync = (ROOT / "modsync").read_text()
        self.assertIn(f'VERSION = {SUITE_VERSION}', source)
        self.assertIn(f'MS_VERSION={SUITE_VERSION}', modsync)
        self.assertIn('["sync", "--ignore-times", str(game_dir), dest]', source)
        self.assertIn('["sync", "--ignore-times", src, str(peer_cache)]', source)
        self.assertIn('"sync-mods-desktop", "modsync"]', source)
        self.assertIn("bindir.mkdir(parents=True, exist_ok=True)", source)

    def test_modsync_treats_cloud_config_as_data(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            games = home / ".config/modsync/games"
            games.mkdir(parents=True)
            marker = home / "should-not-exist"
            (games / "palworld.conf").write_text(
                "HANDLER=ue4ss_workshop\n"
                "APPID=1623730\n"
                "PROJ=Pal\n"
                f'GAME_DIR="$(touch {marker})"\n'
            )
            proc = subprocess.run(
                ["bash", str(ROOT / "modsync"), "list", "palworld"],
                env=dict(os.environ, HOME=str(home)),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertFalse(marker.exists())
            self.assertIn("unsafe config value", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
