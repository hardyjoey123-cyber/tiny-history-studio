"""Connector checks; no real model requests, queue changes, or publishing."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from toon import codex_cli, paths, review, writer


CFG = {"writer": {"engine": "codex_cli", "timeout_seconds": 45, "codex_model": ""},
       "review": {"vision": "codex_cli"}}


class CodexConnector(unittest.TestCase):
    def test_api_credentials_removed(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "secret", "CODEX_API_KEY": "secret",
                                    "OPENAI_BASE_URL": "https://example.invalid", "TOON_TEST_KEEP": "yes"}):
            env = codex_cli.environment()
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("CODEX_API_KEY", env)
        self.assertNotIn("OPENAI_BASE_URL", env)
        self.assertEqual(env["TOON_TEST_KEEP"], "yes")

    def test_api_login_cannot_start_inference(self):
        result = subprocess.CompletedProcess([], 0, "", "Logged in using an API key")
        with patch.object(codex_cli, "command", return_value=["codex.exe"]), \
             patch.object(codex_cli.subprocess, "run", return_value=result) as run:
            with self.assertRaisesRegex(RuntimeError, "ChatGPT sign-in"):
                codex_cli.call("system", "prompt", CFG)
        self.assertEqual(run.call_count, 1)  # login status only, no metered request

    def test_schema_is_strict_without_changing_callers_schema(self):
        schema = {"type": "object", "properties": {"sources": {"type": "array", "items": {
            "type": "object", "properties": {"url": {"type": "string"}}}}}}
        strict = codex_cli.strict_schema(schema)
        self.assertEqual(strict["required"], ["sources"])
        self.assertFalse(strict["additionalProperties"])
        self.assertEqual(strict["properties"]["sources"]["items"]["required"], ["url"])
        self.assertNotIn("required", schema)

    def test_images_search_and_json_output_use_bounded_subscription_call(self):
        def run(args, **kw):
            self.assertIn("read-only", args)
            self.assertIn('forced_login_method="chatgpt"', args)
            self.assertIn('web_search="live"', args)
            self.assertIn("--ephemeral", args)
            self.assertIn("--ignore-user-config", args)
            self.assertIn("--image", args)
            self.assertIn("the prompt", kw["input"])
            self.assertEqual(args[-1], "-")
            self.assertEqual(kw["timeout"], 45)
            schema = json.loads(Path(args[args.index("--output-schema") + 1]).read_text())
            self.assertFalse(schema["additionalProperties"])
            Path(args[args.index("--output-last-message") + 1]).write_text('{"ok":true}')
            return subprocess.CompletedProcess(args, 0, "", "")

        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "review.png"
            image.write_bytes(b"test attachment")
            with patch.object(paths, "DATA", Path(temp)), \
                 patch.object(codex_cli, "command", return_value=["codex.exe"]), \
                 patch.object(codex_cli, "login_status", return_value={"ready": True}), \
                 patch.object(codex_cli.subprocess, "run", side_effect=run):
                self.assertEqual(codex_cli.call("system", "the prompt", CFG, search=True, images=[image],
                                               schema={"type": "object", "properties": {"ok": {"type": "boolean"}}}), {"ok": True})
            self.assertEqual(list((Path(temp) / "llm").iterdir()), [])

    def test_failed_or_invalid_response_is_never_used(self):
        for code, answer in ((1, '{"ok":true}'), (0, "not JSON"), (0, "[]")):
            def run(args, **kw):
                Path(args[args.index("--output-last-message") + 1]).write_text(answer)
                return subprocess.CompletedProcess(args, code, "", "")

            with self.subTest(code=code, answer=answer), tempfile.TemporaryDirectory() as temp, \
                 patch.object(paths, "DATA", Path(temp)), \
                 patch.object(codex_cli, "command", return_value=["codex.exe"]), \
                 patch.object(codex_cli, "login_status", return_value={"ready": True}), \
                 patch.object(codex_cli.subprocess, "run", side_effect=run):
                with self.assertRaises(RuntimeError):
                    codex_cli.call("system", "prompt", CFG)

    def test_writer_routes_factcheck_to_codex_web_search(self):
        with patch.object(codex_cli, "call", return_value={"accurate": True}) as call:
            result = writer._call(["--tools", "WebSearch", "--json-schema", json.dumps(writer.FACTCHECK_SCHEMA)],
                                  "system", "prompt", CFG)
        self.assertTrue(result["accurate"])
        self.assertTrue(call.call_args.kwargs["search"])
        self.assertEqual(call.call_args.kwargs["schema"], writer.FACTCHECK_SCHEMA)

    def test_vision_attaches_real_contact_sheets_and_requires_inspection(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "sheet1.jpg").write_bytes(b"test attachment")
            with patch.object(paths, "SERIES", folder), \
                 patch.object(codex_cli, "call", return_value={"looked_at_images": True, "score": 8, "issues": []}) as call:
                result = review.vision_review(folder, ["sheet1.jpg"], CFG, lambda: True, ["flight"])
            self.assertTrue(result["done"])
            self.assertEqual(result["provider"], "Codex")
            self.assertEqual(call.call_args.kwargs["images"], [folder / "sheet1.jpg"])
            self.assertNotIn("Use the Read tool", call.call_args.args[1])
            with patch.object(paths, "SERIES", folder), \
                 patch.object(codex_cli, "call", return_value={"looked_at_images": False}):
                self.assertFalse(review.vision_review(folder, ["sheet1.jpg"], CFG, lambda: True)["done"])

    def test_switch_selects_both_engines_and_can_be_disabled(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(paths, "ROOT", Path(temp)):
            config = Path(temp) / "config.toml"
            config.write_text('[codex]\nenabled = true\n')
            self.assertEqual(paths.config()["writer"]["engine"], "codex_cli")
            self.assertEqual(paths.config()["review"]["vision"], "codex_cli")
            config.write_text('[codex]\nenabled = false\n')
            self.assertEqual(paths.config()["writer"]["engine"], "claude_cli")
            config.write_text('[codex]\nenabled = true\n[review]\nvision = "off"\n')
            self.assertEqual(paths.config()["review"]["vision"], "off")


if __name__ == "__main__":
    unittest.main()
