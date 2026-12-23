import json
import unittest
from datetime import datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from deploy.clock import run_slot as slots

skill = Path(".agents/skills/crude-oil-monitor")
spec = spec_from_file_location("reader", skill / "scripts/brief.py")
reader = module_from_spec(spec)
spec.loader.exec_module(reader)
raw = json.dumps(
    dict(
        time="2026-12-22T07:30:00+08:00",
        cutoff="2026-12-22T08:00:00+08:00",
        published="2026-12-22T08:01:00+08:00",
        feeds={"shipping": {"source": "hormuz", "date": "2026-12-01", "stale": True}},
        urls={"hormuz": "https://example.org"},
        news=[],
        stock=[],
        brent=[],
        wti=[],
    )
).encode()
now = datetime.fromisoformat("2026-12-22T19:00:00+08:00")


class TestAgent(unittest.TestCase):
    def test_reader(self):
        packet = reader.packet(raw, "test", now)
        self.assertLessEqual(len(packet["leads"]), 12)
        self.assertTrue(packet["evidence"]["feeds"]["shipping"]["stale"])
        self.assertIn("shipping", packet["quality"]["missing"])
        self.assertIn("shipping", packet["quality"]["stale"])
        self.assertEqual(packet["warnings"], [])
        self.assertTrue(reader.packet(raw, "test", now + timedelta(days=1))["warnings"])
        with self.assertRaises(ValueError):
            reader.packet(raw, "test", now, now.date() - timedelta(days=1))
        with self.assertRaises(ValueError):
            reader.packet(raw, "test", now.replace(hour=8))

    def test_no_connection(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "daily" / "2026-12-22.json"
            path.parent.mkdir()
            path.write_bytes(raw)
            self.assertEqual(
                reader.load("local", now.date(), Path(folder), now)["archive"], str(path)
            )

    def test_identical(self):
        self.assertEqual(
            (skill / "scripts/brief.py").read_bytes(),
            Path(".claude/skills/crude-oil-monitor/scripts/brief.py").read_bytes(),
        )

    def test_dispatch_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = json.loads(raw)
            d["time"] = "2026-12-22T07:44:21+08:00"
            with patch.object(slots, "collect", return_value=d) as fetch:
                for _ in range(2):
                    slots.run("2026-12-22", "07:43", now.replace(hour=7, minute=44), root)
                fetch.assert_called_once()
            self.assertTrue((root / "draft.md").exists())
            for minute in [0, 17]:
                slots.run(
                    "2026-12-22",
                    f"08:{minute:02d}",
                    now.replace(hour=8, minute=minute),
                    root,
                )
            self.assertIn("T08:00:", json.loads((root / "latest.json").read_bytes())["published"])
            with self.assertRaises(ValueError):
                slots.run("2026-12-22", "07:43", now, root)


class LocalOnly(unittest.TestCase):
    def test_bundle(self):
        import hashlib
        import io
        import zipfile

        spec = spec_from_file_location("sync_oil", skill / "scripts/sync_oil.py")
        sync = module_from_spec(spec)
        spec.loader.exec_module(sync)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("evidence.json", raw)
        digest = "sha256:" + hashlib.sha256(buf.getvalue()).hexdigest()
        self.assertEqual(sync.unpack(buf.getvalue(), digest, now.date(), "0800"), raw)
        with self.assertRaises(ValueError):
            sync.unpack(buf.getvalue(), "sha256:bad", now.date(), "0800")
        with self.assertRaises(ValueError):
            sync.unpack(buf.getvalue(), digest, now.date() + timedelta(days=1), "0800")

    def test_bars_and_periods(self):
        from collectors.context import parse

        data = (
            '[{"d":"2026-12-22 18:55:00","c":"1","v":2},{"d":"2026-12-22 19:05:00","c":"9","v":1}]'
        )
        self.assertEqual(parse("sc5", data, now)["value"], 1)
        d = json.loads(raw)
        d["feeds"]["stock"] = {"date": "2026-12-18"}
        d["context"] = {"gasoline": {"date": "2026-12-11"}}
        self.assertEqual(
            reader.packet(json.dumps(d), "test", now)["quality"]["weekly_lag"], ["gasoline"]
        )
