import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from symposion.models.client import ModelClient


class ClientTests(unittest.TestCase):
    @patch.dict(os.environ, {"DEEPSEEK_API_KEY": "global-test"})
    def test_project_key_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            with patch("symposion.models.client.ENV_FILE", path):
                with self.assertRaisesRegex(ValueError, "project"):
                    ModelClient.configure("deepseek")
                path.write_text("DEEPSEEK_API_KEY=\n")
                with self.assertRaisesRegex(ValueError, "project"):
                    ModelClient.configure("deepseek")
                path.write_text("DEEPSEEK_API_KEY='local-test'\nDEEPSEEK_MODEL=deepseek-v4-pro")
                client = ModelClient.configure("deepseek")
                self.assertEqual(client.model, "deepseek-v4-pro")
                self.assertEqual(client.key, "local-test")
                self.assertNotIn(client.key, repr(client))
                self.assertEqual(ModelClient.configure("deepseek", "deepseek-flash").model,
                                 "deepseek-flash")

    def test_minimax_configuration_and_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            with patch("symposion.models.client.ENV_FILE", path):
                self.assertEqual(ModelClient.configure("minimax", live=False).model, "MiniMax-M4")
                with self.assertRaisesRegex(ValueError, "MINIMAX_API_KEY"):
                    ModelClient.configure("minimax")
                path.write_text("MINIMAX_API_KEY=local-test\nMINIMAX_MODEL=MiniMax-M3")
                client = ModelClient.configure("minimax")
                self.assertEqual(client.key, "local-test")
                self.assertEqual(client.model, "MiniMax-M3")
                self.assertEqual(ModelClient.configure("minimax", "override").model, "override")
        payload = dict(messages=[dict(role="system", content="Read.")],
                       tools=[dict(type="function", function=dict(name="read", strict=True))],
                       tool_choice="required", parallel_tool_calls=False)
        body = client.prepare(payload)
        self.assertNotIn("tool_choice", body)
        self.assertNotIn("parallel_tool_calls", body)
        self.assertIn("exactly one", body["messages"][0]["content"])
        self.assertEqual(body["tools"][0]["function"], {"name": "read"})
        self.assertTrue(payload["tools"][0]["function"]["strict"])

    @patch("symposion.models.client.urlopen")
    def test_provider_requests(self, send):
        send.return_value.__enter__.return_value.read.return_value = b'{"choices":[]}'
        for provider in ("deepseek", "openai", "minimax"):
            client = ModelClient(provider, "demo", "test-key")
            client.complete({"parallel_tool_calls": False})
            request = send.call_args.args[0]
            if provider == "minimax":
                self.assertEqual(request.full_url, "https://api.minimax.cn/v1/chat/completions")
            else:
                self.assertEqual(request.host, f"api.{provider}.com")
            self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
            self.assertNotIn(b"test-key", request.data)
            body = json.loads(request.data)
            self.assertEqual("parallel_tool_calls" in body, provider == "openai")
            self.assertEqual("thinking" in body, provider == "deepseek")

    def test_single_deepseek_tool_is_explicit(self):
        body = ModelClient("deepseek", "demo", "").prepare({
            "tool_choice": "required", "tools": [{"function": {"name": "search"}}],
        })
        self.assertEqual(body["tool_choice"]["function"]["name"], "search")
