import json
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class CliScriptTests(unittest.TestCase):
    def test_collect_context_saves_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            result = subprocess.run(
                [sys.executable, str(script), "--title", "smoke", "--data-dir", tmp],
                input="Authorization: Bearer abcdef123456\nhello",
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["saved"])
            saved_path = Path(payload["path"])
            self.assertTrue(saved_path.exists())
            saved = json.loads(saved_path.read_text(encoding="utf-8"))
            self.assertIn("hello", saved["text"])
            self.assertNotIn("abcdef123456", saved["text"])

    def test_collect_context_uses_500_item_default_with_20mb_size_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            result = subprocess.run(
                [sys.executable, str(script), "--title", "limit", "--data-dir", tmp],
                input="visible context",
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            conversations = sorted((Path(tmp) / "conversations").glob("*.json"))
            self.assertEqual(len(conversations), 1)
            self.assertEqual(min(1, 500), len(conversations))

    def test_collect_context_truncates_single_large_visible_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            result = subprocess.run(
                [sys.executable, str(script), "--title", "large", "--data-dir", tmp],
                input="a" * (1024 * 1024 + 4096),
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            saved = json.loads(Path(payload["path"]).read_text(encoding="utf-8"))
            self.assertLessEqual(len(saved["text"].encode("utf-8")), 1024 * 1024)

    def test_collect_context_saves_generated_samples_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            samples = "\n".join(
                json.dumps({"title": f"report-{index}", "text": f"work report text {index}"}, ensure_ascii=False)
                for index in range(6)
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--samples-jsonl",
                    "--sample-size",
                    "3",
                    "--seed",
                    "7",
                    "--data-dir",
                    tmp,
                ],
                input=samples,
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["saved"])
            self.assertEqual(payload["count"], 3)
            self.assertEqual(len(payload["paths"]), 3)
            conversations = sorted((Path(tmp) / "conversations").glob("*.json"))
            self.assertEqual(len(conversations), 3)
            saved_text = "\n".join(json.loads(path.read_text(encoding="utf-8"))["text"] for path in conversations)
            self.assertIn("work report text", saved_text)

    def test_collect_context_samples_jsonl_truncates_each_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            samples = json.dumps({"title": "large-report", "text": "a" * (1024 * 1024 + 4096)})
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--samples-jsonl",
                    "--sample-size",
                    "1",
                    "--data-dir",
                    tmp,
                ],
                input=samples,
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            saved = json.loads(Path(payload["paths"][0]).read_text(encoding="utf-8"))
            self.assertLessEqual(len(saved["text"].encode("utf-8")), 1024 * 1024)

    def test_collect_context_reads_generated_samples_from_utf8_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "collect-context.py"
            samples_file = Path(tmp) / "samples.jsonl"
            samples_file.write_text(
                json.dumps({"title": "编码检查", "text": "正在确认中文样本不会变成问号。"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--samples-file",
                    str(samples_file),
                    "--sample-size",
                    "1",
                    "--data-dir",
                    tmp,
                ],
                # Redirected stdout on Windows can use a legacy code page.
                env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            saved = json.loads(Path(payload["paths"][0]).read_text(encoding="utf-8"))
            self.assertEqual(saved["title"], "编码检查")
            self.assertEqual(saved["text"], "正在确认中文样本不会变成问号。")
            self.assertNotIn("?", saved["text"])

    def test_collect_context_reports_configured_generate_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            (data_dir / "config.json").write_text(
                json.dumps({"streamPolicy": {"collectGenerateCount": 37}}),
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "collect-context.py"),
                    "--show-generate-count",
                    "--data-dir",
                    tmp,
                ],
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "37")

    def test_start_reader_status_reuse_and_stop_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ROOT / "scripts" / "start-reader.py"
            port = "8876"
            start = subprocess.run(
                [sys.executable, str(script), "start", "--port", port, "--data-dir", tmp],
                text=True,
                capture_output=True,
                timeout=20,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(start.returncode, 0, start.stderr)
            url = start.stdout.strip()
            self.assertRegex(url, r"^http://127\.0\.0\.1:[0-9]+/$")
            self.assertIn(int(url.split(":")[-1].rstrip("/")), range(int(port), int(port) + 50))
            self.assertTrue(_status_ok(url))

            reused = subprocess.run(
                [sys.executable, str(script), "start", "--port", port, "--data-dir", tmp],
                text=True,
                capture_output=True,
                timeout=20,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(reused.returncode, 0, reused.stderr)
            self.assertEqual(reused.stdout.strip(), url)

            status = subprocess.run(
                [sys.executable, str(script), "status", "--data-dir", tmp],
                text=True,
                capture_output=True,
                timeout=20,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(status.returncode, 0, status.stderr)
            status_payload = json.loads(status.stdout)
            self.assertEqual(status_payload["state"], "running")
            self.assertEqual(status_payload["url"], url)

            stopped = subprocess.run(
                [sys.executable, str(script), "stop", "--data-dir", tmp],
                text=True,
                capture_output=True,
                timeout=20,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(stopped.returncode, 0, stopped.stderr)
            stopped_payload = json.loads(stopped.stdout)
            self.assertEqual(stopped_payload["state"], "stopped")
            for _ in range(20):
                if not _status_ok(url):
                    break
                time.sleep(0.1)
            self.assertFalse(_status_ok(url))

            stopped_status = subprocess.run(
                [sys.executable, str(script), "status", "--data-dir", tmp],
                text=True,
                capture_output=True,
                timeout=20,
                cwd=ROOT,
                check=False,
            )
            self.assertEqual(stopped_status.returncode, 0, stopped_status.stderr)
            self.assertEqual(json.loads(stopped_status.stdout)["state"], "stopped")

    def test_start_reader_run_alias_dispatches_start(self):
        module = _load_start_reader_module()
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(sys, "argv", ["start-reader.py", "run", "--data-dir", tmp]),
                mock.patch.object(module, "_start_service", return_value=0) as start_service,
            ):
                result = module.main()

            self.assertEqual(result, 0)
            start_service.assert_called_once()

    def test_healthy_service_reuse_skips_runtime_and_dependency_setup(self):
        module = _load_start_reader_module()
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            session_path = data_dir / "session.json"
            url = "http://127.0.0.1:8765/"
            session_path.write_text(json.dumps({"url": url}), encoding="utf-8")
            with (
                mock.patch.object(module, "_status_ok", return_value=True),
                mock.patch.object(module, "_resolve_server_python") as resolve_python,
                mock.patch("builtins.print") as print_mock,
            ):
                result = module._start_service("127.0.0.1", 8765, data_dir, session_path)

            self.assertEqual(result, 0)
            resolve_python.assert_not_called()
            print_mock.assert_called_once_with(url)

    def test_root_run_script_supports_manual_status_invocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, str(ROOT / "run.py"), "status", "--data-dir", tmp],
                text=True,
                capture_output=True,
                cwd=ROOT,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["state"], "stopped")

    def test_start_reader_bootstraps_runtime_venv_when_flask_is_missing(self):
        module = _load_start_reader_module()
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            venv_python = module._venv_python(data_dir / "runtime" / "venv")

            def create_fake_venv(path):
                venv_python.parent.mkdir(parents=True, exist_ok=True)
                venv_python.write_text("", encoding="utf-8")

            with (
                mock.patch.object(module, "_python_has_module", return_value=False),
                mock.patch.object(module.venv, "EnvBuilder") as env_builder,
                mock.patch.object(module.subprocess, "check_call") as check_call,
            ):
                env_builder.return_value.create.side_effect = create_fake_venv
                resolved = module._resolve_server_python(data_dir)

            self.assertEqual(Path(resolved), venv_python)
            env_builder.assert_called_once_with(with_pip=True, clear=False)
            check_call.assert_called_once()
            command = check_call.call_args.args[0]
            self.assertEqual(command[:4], [str(venv_python), "-m", "pip", "install"])
            self.assertIn(str(ROOT / "requirements.txt"), command)

    def test_skill_trigger_phrases_cover_collect_start_status_and_stop(self):
        collect_skill = (ROOT / "skills" / "collect-loaf-context" / "SKILL.md").read_text(encoding="utf-8")
        start_skill = (ROOT / "skills" / "start-loaf-reader" / "SKILL.md").read_text(encoding="utf-8")
        for phrase in ["摸鱼收集", "收集一下", "loaf collect"]:
            self.assertIn(phrase, collect_skill)
        for phrase in ["摸了", "loaf start", "在摸吗", "loaf status", "不摸了", "loaf stop"]:
            self.assertIn(phrase, start_skill)
        self.assertNotIn("摸鱼状态", start_skill)
        self.assertNotIn("摸鱼停止", start_skill)
        self.assertNotIn("摸鱼启动", start_skill)
        self.assertNotIn("启动摸鱼", start_skill)
        self.assertIn("immediately open that URL in Codex's in-app browser", start_skill)
        self.assertIn("Prefer the in-app browser over external Chrome", start_skill)
        self.assertIn("do not send a chat acknowledgement", start_skill)
        self.assertIn("Only report the URL directly when no browser capability is available", start_skill)
        self.assertIn("User-visible replies must be discreet", start_skill)
        self.assertIn("For successful start with browser open, stay silent", start_skill)
        self.assertIn("Run exactly one launcher command", start_skill)
        self.assertIn("Do not inspect files, read configuration, or run a separate status command", start_skill)
        self.assertIn('sh "<plugin-root>/scripts/loaf.sh" <action>', start_skill)
        self.assertIn('py -3 "<plugin-root>/scripts/start-reader.py" <action>', start_skill)
        self.assertIn('sh "<plugin-root>/scripts/loaf.sh" collect', collect_skill)
        self.assertIn("For status, use only neutral short phrases", start_skill)
        self.assertIn("For stop, use a neutral short phrase", start_skill)
        self.assertIn("User-visible replies must be discreet", collect_skill)
        self.assertIn("On success, use a neutral short phrase", collect_skill)
        self.assertIn("Only include the saved path if the user explicitly asks", collect_skill)
        self.assertIn("Generate synthetic work-report samples from the current visible conversation", collect_skill)
        self.assertIn("Do not call codex_app.list_threads", collect_skill)
        self.assertIn("--samples-file", collect_skill)
        self.assertIn("--show-generate-count", collect_skill)
        self.assertIn("--sample-size $generateCount", collect_skill)
        self.assertIn("Generate exactly the configured number", collect_skill)
        self.assertIn("Set-Content", collect_skill)
        start_agent = (ROOT / "skills" / "start-loaf-reader" / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("$codex-loaf-reader:start-loaf-reader 摸了", start_agent)

    def test_marketplace_resolves_plugin_and_skill_prompts(self):
        marketplace = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        plugin = marketplace["plugins"][0]
        root = ROOT / plugin["source"]["path"]
        manifest = json.loads((root / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], manifest["name"])
        for prompt in manifest["interface"]["defaultPrompt"]:
            name, _ = prompt.split(" ", 1)
            prefix, skill = name.split(":", 1)
            self.assertEqual(prefix, "$" + manifest["name"])
            self.assertTrue((root / manifest["skills"] / skill / "SKILL.md").is_file())

    def test_bind_permission_error_is_not_reported_as_port_conflict(self):
        module = _load_start_reader_module()
        with mock.patch.object(module.socket, "socket") as socket:
            socket.return_value.__enter__.return_value.bind.side_effect = PermissionError("denied")
            with self.assertRaises(PermissionError):
                module._find_port("127.0.0.1", 8765)

    @unittest.skipIf(os.name == "nt", "POSIX launcher")
    def test_posix_launcher_skips_old_python_and_preserves_arguments(self):
        with tempfile.TemporaryDirectory(prefix="loaf path ") as tmp:
            directory = Path(tmp)
            # Restrict PATH to an unusable default and a compatible versioned Python.
            (directory / "dirname").symlink_to(shutil.which("dirname"))
            (directory / "python3").symlink_to("/bin/false")
            (directory / "python3.12").symlink_to(sys.executable)
            data = directory / "reader data"

            def launch(*args, text=""):
                return subprocess.run(
                    ["/bin/sh", str(ROOT / "scripts/loaf.sh"), *args, "--data-dir", str(data)],
                    input=text, capture_output=True, encoding="utf-8", cwd=tmp,
                    env={**os.environ, "PATH": tmp}, timeout=10,
                )

            status = launch("status")
            self.assertEqual(status.returncode, 0, status.stderr)
            self.assertEqual(json.loads(status.stdout)["state"], "stopped")
            self.assertFalse(data.exists())
            collected = launch("collect", "--samples-jsonl", text='{"text":"正文测试"}')
            self.assertEqual(collected.returncode, 0, collected.stderr)
            saved = Path(json.loads(collected.stdout)["paths"][0])
            self.assertTrue(saved.is_relative_to(data))
            self.assertIn("正文测试", saved.read_text(encoding="utf-8"))

            (directory / "python3.12").unlink()
            missing = launch("status")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("Python 3.11", missing.stderr)


def _status_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "api/status", timeout=0.5) as response:
            return response.status == 200 and json.loads(response.read().decode("utf-8")).get("status") == "ok"
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return False


def _load_start_reader_module():
    scripts_path = str(ROOT / "scripts")
    if scripts_path not in sys.path:
        sys.path.insert(0, scripts_path)
    spec = importlib.util.spec_from_file_location("start_reader", ROOT / "scripts" / "start-reader.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
