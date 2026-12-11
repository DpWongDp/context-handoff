"""临时目录测试，不安装到真实配置。"""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import install


class PackageTests(unittest.TestCase):
    def test_merge_preserves_and_is_idempotent(self):
        original = {"custom": 42, "hooks": {"Stop": [{"hooks": [{"command": "other"}]}],
                    "SessionStart": [{"matcher": "startup", "hooks": [{"command": "existing"}]}]}}
        result = install.merge_hooks(copy.deepcopy(original), "new command", True)
        self.assertEqual(result["hooks"]["Stop"], original["hooks"]["Stop"])
        self.assertEqual(result["hooks"]["SessionStart"][0], original["hooks"]["SessionStart"][0])
        self.assertEqual(result, install.merge_hooks(copy.deepcopy(result), "new command", True))

    def test_old_hook_conflict(self):
        with self.assertRaises(ValueError):
            install.merge_hooks({"hooks": {"SessionStart": [{"hooks": [
                {"command": "pwsh context_compaction.ps1"}]}]}}, "new", False)

    def test_mac_quote(self):
        import shlex
        command = install.command_for("/Applications/Power Shell/pwsh", "/Users/a'b/中文 x.ps1", False)
        self.assertEqual(shlex.split(command), ["/Applications/Power Shell/pwsh", "-NoProfile",
                         "-NonInteractive", "-File", "/Users/a'b/中文 x.ps1"])

    def test_unowned_manifest_blocks_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            destination = root / "codex/context-handoff"
            destination.mkdir(parents=True)
            manifest = destination / "installed.json"
            manifest.write_text('{"package":"other"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                install.install(root / "codex", root / "skills", "confirm", "unused", True)
            self.assertEqual(manifest.read_text(), '{"package":"other"}')
            self.assertFalse((root / "codex/hooks.json").exists())

    def test_install_and_hook_modes(self):
        pwsh = install.detect_pwsh()
        with tempfile.TemporaryDirectory(prefix="handoff-test-") as temporary:
            root = Path(temporary) / "中文 space ' quote"
            codex, skills = root / "codex", root / "skills"
            codex.mkdir(parents=True)
            (codex / "hooks.json").write_text('{"custom":true,"hooks":{"Stop":[]}}', encoding="utf-8")
            for mode in ("confirm", "auto"):
                backup = install.install(codex, skills, mode, pwsh, os.name == "nt")
                self.assertTrue((backup / "manifest.json").exists())
                config = install.read_json(codex / "hooks.json", {})
                self.assertTrue(config["custom"])
                self.assertEqual(len(config["hooks"]["SessionStart"]), 1)
                handler = config["hooks"]["SessionStart"][0]["hooks"][0]
                for number in range(1, 5):
                    event = {"hook_event_name": "SessionStart", "source": "compact", "session_id": mode}
                    if os.name == "nt":
                        command = [pwsh, "-NoProfile", "-Command", handler["commandWindows"]]
                    else:
                        command = ["/bin/sh", "-c", handler["command"]]
                    process = subprocess.run(command, input=json.dumps(event), encoding="utf-8",
                                             capture_output=True, check=True, timeout=10)
                    text = json.loads(process.stdout)["hookSpecificOutput"]["additionalContext"]
                    self.assertIn(f"累计压缩 {number} 次", text)
                    if number >= 3:
                        self.assertIn("持续授权自动创建" if mode == "auto" else "未确认不得创建", text)
            script = codex / "context-handoff/context-handoff-hook.ps1"
            state = codex / "context-handoff/state/broken.json"
            state.write_text("invalid", encoding="utf-8")
            event = {"hook_event_name": "SessionStart", "source": "compact", "session_id": "broken"}
            result = subprocess.run([pwsh, "-NoProfile", "-File", str(script)], input=json.dumps(event),
                                    encoding="utf-8", capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("systemMessage", json.loads(result.stdout))
            self.assertEqual(state.read_text(), "invalid")
            self.assertFalse((codex / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
