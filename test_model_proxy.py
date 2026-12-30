import json
import tempfile
import unittest
from pathlib import Path

from serve import (
    build_outgoing_model_body,
    local_ollama_api_base,
    sanitized_model_settings,
    trusted_model_settings,
)


class TrustedModelSettingsTests(unittest.TestCase):
    def settings(self, agent, requested=None):
        config = {
            "tools": [
                {"name": "desk", "llm_config": {"model_name": "default"}},
                {"name": "reporter", "llm_config": {
                    "model_name": "qwen3:4b",
                    "max_completion_tokens": 8192,
                    "timeout_ms": 240000,
                }},
            ]
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "desk.template.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            return trusted_model_settings(agent, requested, path, default_model="fallback-model")

    def test_reporter_uses_trusted_token_and_timeout_limits(self):
        self.assertEqual(self.settings("reporter"), {
            "model_name": "qwen3:4b",
            "max_completion_tokens": 8192,
            "timeout_seconds": 240,
        })

    def test_other_agents_keep_default_4096_budget(self):
        self.assertEqual(self.settings("desk"), {
            "model_name": "fallback-model",
            "max_completion_tokens": 4096,
            "timeout_seconds": 60,
        })

    def test_request_timeout_can_only_shorten_trusted_timeout(self):
        self.assertEqual(self.settings("reporter", "30000")["timeout_seconds"], 30)
        self.assertEqual(self.settings("reporter", "900000")["timeout_seconds"], 240)

    def test_unknown_agent_cannot_claim_reporter_budget(self):
        self.assertEqual(self.settings("unknown", "900000"), {
            "model_name": "fallback-model",
            "max_completion_tokens": 4096,
            "timeout_seconds": 60,
        })

    def test_reporter_outgoing_body_uses_trusted_settings_and_no_unsupported_reasoning_parameter(self):
        caller_body = {
            "model": "untrusted-model",
            "max_tokens": 32,
            "max_completion_tokens": 64,
            "reasoning_effort": "high",
            "think": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": "synthetic"}],
        }
        settings = self.settings("reporter")
        outgoing = build_outgoing_model_body(caller_body, settings, "reporter", "high", [True])
        self.assertEqual(outgoing["model"], "qwen3:4b")
        self.assertEqual(outgoing["max_completion_tokens"], 8192)
        self.assertEqual(outgoing["n"], 1)
        self.assertNotIn("max_tokens", outgoing)
        self.assertNotIn("reasoning_effort", outgoing)
        self.assertNotIn("think", outgoing)
        self.assertEqual(outgoing["stream_options"], {"include_usage": True})
        self.assertEqual(sanitized_model_settings(outgoing, "reporter", 240, [True]), {
            "agent": "reporter", "model": "qwen3:4b", "max_completion_tokens": 8192,
            "max_tokens": None, "reasoning_effort": None, "think": None,
            "thinking_values": [True], "think_false_supported": False,
            "stream_options_include_usage": True, "timeout_seconds": 240,
        })

    def test_reporter_sends_api_think_false_only_when_metadata_advertises_false(self):
        outgoing = build_outgoing_model_body({"messages": []}, self.settings("reporter"), "reporter",
                                             thinking_values=[True, False])
        self.assertIs(outgoing.get("think"), False)
        self.assertNotIn("reasoning_effort", outgoing)

    def test_local_ollama_api_base_is_detected_without_treating_remote_providers_as_ollama(self):
        self.assertEqual(local_ollama_api_base("http://localhost:11434/v1"), "http://localhost:11434")
        self.assertEqual(local_ollama_api_base("http://127.0.0.1:11434/v1"), "http://127.0.0.1:11434")
        self.assertIsNone(local_ollama_api_base("https://api.openai.com/v1"))


if __name__ == "__main__":
    unittest.main()
