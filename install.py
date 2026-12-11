"""安装上下文交接，使用 Python 3 标准库；不修改现有 AGENTS.md。"""
import argparse
import datetime
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent
MARKER = "context-handoff-package/v1"


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".handoff-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def detect_pwsh(explicit=None):
    candidates = [explicit] if explicit else [
        r"C:\Program Files\PowerShell\7\pwsh.exe",
        "/opt/homebrew/bin/pwsh", "/usr/local/bin/pwsh",
        shutil.which("pwsh"),
    ]
    for candidate in candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        result = subprocess.run([str(candidate), "-NoProfile", "-NonInteractive", "-Command",
                                 "$PSVersionTable.PSVersion.Major"],
                                capture_output=True, text=True, timeout=15)
        if result.returncode == 0 and result.stdout.strip().isdigit() and int(result.stdout.strip()) >= 7:
            return str(Path(candidate).resolve())
    raise ValueError("未找到 PowerShell 7。请安装后重试，或用 --pwsh 指定可执行文件。")


def command_for(pwsh, script, windows):
    if windows:
        quote = lambda value: "'" + str(value).replace("'", "''") + "'"
        return "& " + quote(pwsh) + " -NoProfile -NonInteractive -File " + quote(script)
    return shlex.join([str(pwsh), "-NoProfile", "-NonInteractive", "-File", str(script)])


def merge_hooks(config, command, windows):
    if not isinstance(config, dict):
        raise ValueError("hooks.json 顶层必须是对象。")
    hooks = config.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("hooks 必须是对象。")
    groups = hooks.setdefault("SessionStart", [])
    if not isinstance(groups, list):
        raise ValueError("SessionStart 必须是数组。")
    remaining = []
    for group in groups:
        handlers = group.get("hooks", [])
        kept = []
        for handler in handlers:
            owned = handler.get("statusMessage") == MARKER
            commands = str(handler.get("command", "")) + str(handler.get("commandWindows", ""))
            if not owned and ("context_compaction.ps1" in commands or "context-handoff-hook.ps1" in commands):
                raise ValueError("已有其他版本的上下文交接 Hook。请先禁用旧注册，防止重复计数。")
            if not owned:
                kept.append(handler)
        if kept or not handlers:
            remaining.append(dict(group, hooks=kept))
    handler = {"type": "command", "command": command, "timeout": 10,
               "statusMessage": MARKER, "additionalContextLimit": 2000}
    if windows:
        handler["commandWindows"] = command
    remaining.append({"matcher": "^compact$", "hooks": [handler]})
    hooks["SessionStart"] = remaining
    return config


def install(codex_dir, skills_dir, mode, pwsh, windows):
    destination = codex_dir / "context-handoff"
    skill = skills_dir / "context-handoff" / "SKILL.md"
    manifest = destination / "installed.json"
    if mode not in ("auto", "confirm"):
        raise ValueError("交接模式必须是 auto 或 confirm。")
    if manifest.exists():
        installed = read_json(manifest, {})
        if (not isinstance(installed, dict) or installed.get("package") != MARKER
                or installed.get("skillPath") != str(skill)):
            raise ValueError("已有安装记录与本次目标不匹配，请核对原技能目录后重试。")
    if (skill.exists() or destination.exists()) and not manifest.exists():
        raise ValueError("发现非本安装包管理的同名 Skill 或目录，已停止安装；请先备份并处理冲突。")
    legacy = codex_dir / "skills" / "context-handoff" / "SKILL.md"
    if legacy.exists() and legacy.resolve() != skill.resolve():
        raise ValueError("检测到 .codex/skills 下的旧版 context-handoff，请先备份并移出技能目录。")
    toml = codex_dir / "config.toml"
    if toml.exists():
        text = toml.read_text(encoding="utf-8-sig")
        if "context_compaction.ps1" in text or "context-handoff-hook.ps1" in text:
            raise ValueError("config.toml 中已有交接 Hook 注册，请先处理旧注册。")
    hooks_path = codex_dir / "hooks.json"
    config = read_json(hooks_path, {})
    command = command_for(pwsh, destination / "context-handoff-hook.ps1", windows)
    config = merge_hooks(config, command, windows)
    settings = {"mode": mode, "selectedAt": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    files = {
        destination / "context-handoff-hook.ps1": (ROOT / "payload/context-handoff-hook.ps1").read_bytes(),
        destination / "settings.json": json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8"),
        skill: (ROOT / "payload/SKILL.md").read_bytes(),
        manifest: json.dumps({"package": MARKER, "skillPath": str(skill), "pwsh": pwsh}).encode("utf-8"),
        hooks_path: json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8"),
    }
    originals = {p: p.read_bytes() if p.exists() else None for p in files}
    backup = codex_dir / "context-handoff-backups" / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    for index, (path, content) in enumerate(originals.items()):
        if content is not None:
            atomic_write(backup / str(index), content)
    atomic_write(backup / "manifest.json", json.dumps(
        [{"path": str(p), "backup": str(i) if data is not None else None}
         for i, (p, data) in enumerate(originals.items())], ensure_ascii=False, indent=2).encode("utf-8"))
    written = []
    try:
        for path, data in files.items():
            atomic_write(path, data)
            written.append(path)
    except Exception:
        for path in reversed(written):
            if originals[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, originals[path])
        raise
    return backup


def main():
    parser = argparse.ArgumentParser(description="安装上下文交接（Windows / macOS）")
    parser.add_argument("--mode", choices=["confirm", "auto"], help="指定模式即表示安装者明确选择；默认交互询问")
    parser.add_argument("--pwsh", help="PowerShell 7 可执行文件路径")
    parser.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".agents" / "skills")
    args = parser.parse_args()
    if sys.platform not in ("win32", "darwin"):
        parser.error("本安装包面向 Windows 和 macOS。")
    pwsh = detect_pwsh(args.pwsh)
    print("PowerShell:", pwsh)
    mode = args.mode
    if mode is None:
        if not sys.stdin.isatty():
            raise ValueError("非交互安装必须明确指定 --mode confirm 或 --mode auto。")
        print("1. 确认后交接（默认）：第三次压缩生成交接包，等你确认后创建新任务。")
        print("2. 自动交接：授权第三次压缩后自动创建同目录的新任务并继续原工作。")
        choice = input("请选择 [1/2，回车选 1]：").strip()
        if choice not in ("", "1", "2"):
            raise ValueError("选择无效，未安装。")
        mode = "auto" if choice == "2" else "confirm"
    backup = install(args.codex_home.expanduser().resolve(), args.skills_dir.expanduser().resolve(), mode, pwsh, os.name == "nt")
    print("安装完成，模式：", mode)
    print("配置备份：", backup)
    print("请重新加载 Codex，审核并信任新增 Hook；尚未验证真实压缩与任务创建。")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("安装失败：", error, file=sys.stderr)
        sys.exit(1)
