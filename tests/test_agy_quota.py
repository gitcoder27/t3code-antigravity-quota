import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def load_core():
    loader = importlib.machinery.SourceFileLoader("agy_quota_core", str(ROOT / "bin" / "agy-quota"))
    spec = importlib.util.spec_from_loader("agy_quota_core", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_server():
    loader = importlib.machinery.SourceFileLoader("agy_quota_server", str(ROOT / "bin" / "agy-quota-server"))
    spec = importlib.util.spec_from_loader("agy_quota_server", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


core = load_core()
server = load_server()


def make_result(slot: int, g_5h: float, g_5h_reset: str, g_wk: float, g_wk_reset: str, tp_wk: float = 1.0):
    return {
        "ok": True,
        "checkedAt": "2026-12-01T05:00:00Z",
        "profile": {
            "slot": slot,
            "id": f"antigravity_{slot}",
            "label": f"Antigravity {slot}",
            "providerInstanceId": f"antigravity_{slot}",
            "home": f"~/.agy-quota-profiles/{slot}",
        },
        "groups": [
            {
                "name": "Gemini Models",
                "buckets": [
                    {
                        "id": "gemini-weekly",
                        "name": "Weekly Limit Remaining",
                        "window": "weekly",
                        "remaining_fraction": g_wk,
                        "reset_time": g_wk_reset,
                    },
                    {
                        "id": "gemini-5h",
                        "name": "Five Hour Limit Remaining",
                        "window": "5h",
                        "remaining_fraction": g_5h,
                        "reset_time": g_5h_reset,
                    },
                ],
            },
            {
                "name": "Claude and GPT models",
                "buckets": [
                    {
                        "id": "3p-weekly",
                        "name": "Weekly Limit Remaining",
                        "window": "weekly",
                        "remaining_fraction": tp_wk,
                        "reset_time": "1970-01-01T00:00:00Z",
                    },
                    {
                        "id": "3p-5h",
                        "name": "Five Hour Limit Remaining",
                        "window": "5h",
                        "remaining_fraction": 1.0,
                        "reset_time": "1970-01-01T00:00:00Z",
                    },
                ],
            },
        ],
    }


class AgyQuotaTests(unittest.TestCase):
    def test_gemini_only_filter_and_ordering(self):
        r1 = make_result(1, 0.8, "2026-12-01T09:00:00Z", 0.5, "2026-12-04T12:00:00Z", tp_wk=0.5)
        resp = core.build_http_quota_response([r1], include_all=False, now_ts=1796100000.0)
        self.assertEqual(resp["version"], 1)
        # Single account: no pooled-total synthetic entry
        self.assertEqual(len(resp["accounts"]), 1)
        acct = resp["accounts"][0]
        self.assertEqual(acct["providerInstanceId"], "antigravity_1")
        self.assertTrue(acct["label"].startswith("Antigravity 1 (refreshed "))
        ids = [w["id"] for w in acct["windows"]]
        self.assertEqual(ids, ["gemini-5h", "gemini-weekly"])
        self.assertEqual(acct["windows"][0]["kind"], "session")
        self.assertEqual(acct["windows"][0]["usedPercent"], 20.0)
        self.assertEqual(acct["windows"][1]["kind"], "weekly")
        self.assertEqual(acct["windows"][1]["usedPercent"], 50.0)

    def test_include_all_omits_epoch_reset(self):
        r1 = make_result(1, 1.0, "2026-12-01T09:00:00Z", 1.0, "2026-12-04T12:00:00Z")
        resp = core.build_http_quota_response([r1], include_all=True, now_ts=1796100000.0)
        windows = {w["id"]: w for w in resp["accounts"][0]["windows"]}
        self.assertIn("3p-5h", windows)
        self.assertNotIn("resetsAt", windows["3p-5h"])
        self.assertNotIn("resetsAt", windows["3p-weekly"])

    def test_pooled_summary_math_and_wave_grouping(self):
        # now_ts = 2026-12-01T05:00:00Z
        now_ts = 1796101200.0
        r1 = make_result(1, 1.0, "2026-12-01T10:00:00Z", 0.6, "2026-12-04T12:48:19Z")
        r2 = make_result(2, 0.7, "2026-12-01T08:30:00Z", 0.4, "2026-12-04T12:48:05Z")
        resp = core.build_http_quota_response([r1, r2], include_all=False, now_ts=now_ts)
        self.assertEqual(len(resp["accounts"]), 3)
        pooled = resp["accounts"][0]
        self.assertEqual(pooled["id"], "pooled-total")
        self.assertNotIn("providerInstanceId", pooled)
        self.assertTrue(pooled["label"].startswith("Pooled Total (2 accounts · refreshed "))

        w_5h = pooled["windows"][0]
        # avg remaining = (1.0 + 0.7) / 2 = 0.85 -> 15% used
        self.assertEqual(w_5h["usedPercent"], 15.0)
        # earliest spent 5h reset is r2 at 08:30 (+15% of pool restored)
        self.assertEqual(w_5h["resetsAt"], "2026-12-01T08:30:00Z")
        self.assertIn("1.70/2", w_5h["label"])
        self.assertIn("+15% next", w_5h["label"])

        w_wk = pooled["windows"][1]
        # avg remaining = (0.6 + 0.4) / 2 = 0.50 -> 50% used
        # both weekly resets are within 14s (<5 min), so wave restores full +50%
        self.assertEqual(w_wk["usedPercent"], 50.0)
        self.assertEqual(w_wk["resetsAt"], "2026-12-04T12:48:05Z")
        self.assertIn("1.00/2", w_wk["label"])
        self.assertIn("+50% next", w_wk["label"])

    def test_profile_email_formatting(self):
        r1 = make_result(1, 0.9, "2026-12-01T09:00:00Z", 0.8, "2026-12-04T12:00:00Z")
        r1["profile"]["email"] = "dev@example.com"
        r2 = make_result(2, 0.9, "2026-12-01T09:00:00Z", 0.8, "2026-12-04T12:00:00Z")
        resp = core.build_http_quota_response([r1, r2], include_all=False, now_ts=1796100000.0)
        self.assertEqual(resp["accounts"][1]["label"], "Antigravity 1 (dev@example.com)")
        self.assertEqual(resp["accounts"][2]["label"], "Antigravity 2")

    def test_save_cache_uses_checked_at_timestamp(self):
        r1 = make_result(1, 0.9, "2026-12-01T09:00:00Z", 0.8, "2026-12-04T12:00:00Z")
        r1["checkedAt"] = "2026-12-01T05:00:00Z"
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            cache_file = cache_dir / "cache.json"
            with mock.patch.object(core, "CACHE_DIR", cache_dir), mock.patch.object(core, "CACHE_FILE", cache_file):
                payload = core.save_cache([r1])
                self.assertEqual(payload["updatedAtIso"], "2026-12-01T05:00:00Z")
                self.assertEqual(payload["updatedAt"], core.results_checked_at_timestamp([r1]))

    def test_server_reloads_metadata_without_resetting_ttl_and_prefetches_when_active(self):
        r1 = make_result(1, 0.9, "2026-12-01T09:00:00Z", 0.8, "2026-12-04T12:00:00Z")
        r1["checkedAt"] = "2026-12-01T05:00:00Z"
        checked_ts = core.results_checked_at_timestamp([r1])
        assert checked_ts is not None
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            cache_file = cache_dir / "cache.json"
            with (
                mock.patch.object(server.core, "CACHE_DIR", cache_dir),
                mock.patch.object(server.core, "CACHE_FILE", cache_file),
                mock.patch.object(server.core, "ensure_profiles_config", return_value=[r1["profile"]]),
                mock.patch.object(server.core, "has_profile_dir", return_value=True),
            ):
                server.core.save_cache([r1])
                store = server.QuotaStore()
                self.assertEqual(store._last_refresh_ok_at, checked_ts)

                # Metadata-only save (e.g. set-email) updates labels without advancing cache timestamp.
                r1_email = dict(r1)
                r1_email["profile"] = {**r1["profile"], "email": "dev@example.com"}
                server.core.save_cache([r1_email])
                # Force distinct mtime_ns even on coarse filesystems.
                stat = cache_file.stat()
                os_utime_ns = (stat.st_atime_ns, stat.st_mtime_ns + 1_000_000)
                import os

                os.utime(cache_file, ns=os_utime_ns)
                store._reload_cache_if_newer_on_disk()
                self.assertEqual(store._last_refresh_ok_at, checked_ts)
                self.assertIn("dev@example.com", store._http_response["accounts"][0]["label"])

                # Idle server (no client read /usage) does not prefetch.
                with mock.patch.object(store, "trigger_refresh", return_value=True) as trig:
                    self.assertFalse(store.maybe_prefetch(now=checked_ts + server.TTL_SECONDS - 10))
                    trig.assert_not_called()

                    # Once a client reads /usage, prefetch fires ahead of TTL.
                    store._last_request_at = checked_ts + 300
                    self.assertFalse(store.maybe_prefetch(now=checked_ts + 300))
                    self.assertTrue(store.maybe_prefetch(now=checked_ts + server.TTL_SECONDS - 10))
                    trig.assert_called_once_with(force=False)


if __name__ == "__main__":
    unittest.main()
