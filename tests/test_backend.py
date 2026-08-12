from __future__ import annotations

import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).parents[1] / "backend" / "dashboard" / "plugin_api.py"
spec = importlib.util.spec_from_file_location("codex_usage_meter_api", MODULE_PATH)
api = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = api
spec.loader.exec_module(api)


class UsageNormalizationTests(unittest.TestCase):
    def test_normalizes_weekly_and_five_hour_windows(self):
        result = api._normalize_payload(
            {
                "rateLimits": {
                    "planType": "pro",
                    "rateLimitReachedType": None,
                    "primary": {"usedPercent": 25, "windowDurationMins": 300, "resetsAt": 100},
                    "secondary": {"usedPercent": 40.5, "windowDurationMins": 10080, "resetsAt": 200},
                }
            }
        )
        self.assertEqual(result["planType"], "pro")
        self.assertEqual([item["label"] for item in result["windows"]], ["5-hour limit", "Weekly limit"])
        self.assertEqual([item["remainingPercent"] for item in result["windows"]], [75.0, 59.5])

    def test_falls_back_to_codex_bucket(self):
        result = api._normalize_payload(
            {
                "rateLimitsByLimitId": {
                    "codex": {
                        "primary": {"usedPercent": 1, "windowDurationMins": 10080, "resetsAt": 300}
                    }
                }
            }
        )
        self.assertEqual(result["windows"][0]["remainingPercent"], 99.0)

    def test_rejects_missing_windows(self):
        with self.assertRaisesRegex(RuntimeError, "no active"):
            api._normalize_payload({"rateLimits": {"primary": None, "secondary": None}})

    def test_clamps_backend_percentages(self):
        result = api._normalize_payload(
            {"rateLimits": {"primary": {"usedPercent": 123, "windowDurationMins": 60, "resetsAt": None}}}
        )
        self.assertEqual(result["windows"][0]["remainingPercent"], 0.0)

    def test_source_labels_never_expose_subagent_metadata(self):
        raw = '{"subagent":{"thread_spawn":{"parent_thread_id":"private","agent_path":"/secret"}}}'
        self.assertEqual(api._source_label(raw), "Codex subagents")
        self.assertEqual(api._source_label("vscode"), "Codex app / IDE")

    def test_reads_only_aggregate_codex_source_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "state_5.sqlite"
            connection = sqlite3.connect(database)
            connection.execute(
                "CREATE TABLE threads (source TEXT, model_provider TEXT, tokens_used INTEGER, title TEXT)"
            )
            connection.executemany(
                "INSERT INTO threads VALUES (?, 'openai', ?, ?)",
                [("vscode", 100, "private title"), ("vscode", 50, "another"), ("cli", 25, "secret")],
            )
            connection.commit()
            connection.close()
            rows = api._read_codex_sources(Path(directory))
        self.assertEqual(
            sorted(rows, key=lambda row: row["label"]),
            [
                {"label": "Codex CLI", "threads": 1, "tokens": 25},
                {"label": "Codex app / IDE", "threads": 2, "tokens": 150},
            ],
        )
        self.assertNotIn("title", repr(rows).lower())

    def test_attribution_separates_provider_total_from_local_estimate(self):
        payload = {
            "_codexHome": "C:/codex",
            "_accountUsage": {
                "summary": {"lifetimeTokens": 1000},
                "dailyUsageBuckets": [{"startDate": "2026-08-10", "tokens": 200}],
            },
        }
        with patch.object(api, "_read_codex_sources", return_value=[{"label": "Codex CLI", "threads": 2, "tokens": 300}]), patch.object(
            api, "_read_hermes_codex_usage", return_value={"label": "Hermes Agent", "threads": 1, "tokens": 200}
        ):
            result = api._usage_attribution(payload)
        self.assertFalse(result["authoritative"])
        self.assertEqual(result["accountToday"], {"date": "2026-08-10", "tokens": 200})
        self.assertEqual(result["coveragePercent"], 50.0)
        self.assertEqual(result["unattributedTokens"], 500)
        self.assertEqual(result["sources"][0]["sharePercent"], 60.0)

    def test_local_database_failure_does_not_block_provider_usage(self):
        payload = {
            "_codexHome": "C:/synthetic-codex-home",
            "_accountUsage": {"summary": {"lifetimeTokens": 100}},
        }
        with patch.object(api, "_read_codex_sources", side_effect=sqlite3.OperationalError("schema drift")), patch.object(
            api, "_read_hermes_codex_usage", side_effect=sqlite3.OperationalError("schema drift")
        ):
            result = api._usage_attribution(payload)
        self.assertIsNotNone(result)
        self.assertEqual(result["sources"], [])

    def test_unexpected_errors_do_not_expose_local_paths(self):
        private_path = "C:" + "/" + "Users/" + "private/account/auth.json"
        message = api._safe_error_message(RuntimeError(private_path))
        self.assertNotIn("Users", message)
        self.assertNotIn("auth.json", message)
        self.assertIn("temporarily unavailable", message)


class FrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugin = (Path(__file__).parents[1] / "plugin.js").read_text(encoding="utf-8")

    def test_rejected_explanatory_copy_stays_removed(self):
        self.assertNotIn("Local histories cover about", self.plugin)
        self.assertNotIn("Limits and account totals are provider facts", self.plugin)

    def test_hover_card_closes_promptly_after_pointer_leaves(self):
        self.assertIn("setTimeout(() => setOpen(false), 70)", self.plugin)
        fixture_marker = "TEMP" + "_VISUAL_QA_FORCE_OPEN"
        self.assertNotIn(fixture_marker, self.plugin)

    def test_chasing_light_is_subtle_and_reduced_motion_safe(self):
        self.assertIn("prefers-reduced-motion:reduce", self.plugin)
        self.assertIn("codex-meter-chase-static", self.plugin)
        self.assertIn("stroke: '#e1deff'", self.plugin)
        self.assertIn("strokeDasharray: '290 960'", self.plugin)
        self.assertIn("strokeDasharray: '220 1030'", self.plugin)
        self.assertIn("strokeDasharray: '78 1172'", self.plugin)
        self.assertIn("style: { filter: 'blur(3px)' }", self.plugin)
        self.assertIn("opacity: 0.92", self.plugin)
        self.assertIn("attributeName: 'stroke-dashoffset'", self.plugin)
        self.assertIn("to: -1250", self.plugin)
        self.assertIn("dur: '2.2s'", self.plugin)
        self.assertIn("repeatCount: 'indefinite'", self.plugin)

        self.assertIn("rx: 8", self.plugin)
        self.assertNotIn("conic-gradient", self.plugin)
        self.assertNotIn("codex-meter-chase h-px", self.plugin)


if __name__ == "__main__":
    unittest.main()
