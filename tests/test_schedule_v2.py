"""Offline schedule tests; no network, GitHub writes, or external dependencies."""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PATHS = {name: BASE / ".github/workflows" / (name + ".yml") for name in ("collector", "daily-opening", "daily-results")}

def field(spec, maximum):
    out = set()
    for section in spec.split(","):
        if section == "*":
            out.update(range(maximum))
        elif "-" in section:
            left, right = map(int, section.split("-", 1))
            if left > right or left < 0 or right >= maximum:
                raise ValueError(section)
            out.update(range(left, right + 1))
        else:
            value = int(section)
            if value < 0 or value >= maximum:
                raise ValueError(section)
            out.add(value)
    return out

def crons(name):
    content = PATHS[name].read_text(encoding="utf-8")
    return re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', content, re.M)

def moments(spec):
    parts = spec.split()
    if len(parts) != 5 or parts[2] != "*" or parts[3] != "*":
        raise ValueError(spec)
    minute, hour, dow = field(parts[0], 60), field(parts[1], 24), field(parts[4], 7)
    return {day * 1440 + h * 60 + m for day in dow for h in hour for m in minute}

def schedule(name):
    all_moments = set()
    for spec in crons(name):
        current = moments(spec)
        if current & all_moments:
            raise ValueError("overlapping triggers within " + name)
        all_moments.update(current)
    return all_moments

class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.collector = schedule("collector")
        cls.opening = schedule("daily-opening")
        cls.results = schedule("daily-results")

    def test_daily_count(self):
        self.assertEqual((len(self.collector), len(self.opening), len(self.results)), (84, 7, 21))

    def test_over_95_percent_fewer_collector_starts(self):
        self.assertGreaterEqual((288 - len(self.collector) / 7) / 288, .95)

    def test_turkey_quota_time_slots(self):
        local = {(t % 1440 + 180) % 1440 for t in self.collector}
        wanted = ({h * 60 + 17 for h in (1, 4, 7, 10, 12, 14, 16, 18, 20, 21, 22)}
                  | {23 * 60 + 43})
        self.assertEqual(local, wanted)

    def test_daily_observation_and_results(self):
        self.assertEqual({(t % 1440 + 180) % 1440 for t in self.opening}, {23 * 60 + 59})
        self.assertEqual({(t % 1440 + 180) % 1440 for t in self.results}, {8 * 60 + 5, 12 * 60 + 5, 18 * 60 + 5})

    def test_no_same_minute_across_workflows(self):
        self.assertFalse(self.collector & self.opening)
        self.assertFalse(self.collector & self.results)
        self.assertFalse(self.opening & self.results)

    def test_max_180_minutes_between_collector_runs(self):
        daily = sorted(t for t in self.collector if t < 1440)
        gaps = [b - a for a, b in zip(daily, daily[1:])] + [daily[0] + 1440 - daily[-1]]
        self.assertEqual((len(daily), max(gaps)), (12, 180))

    def test_single_core_runner(self):
        for name, path in PATHS.items():
            with self.subTest(name=name):
                txt = path.read_text(encoding="utf-8")
                self.assertEqual(
                    re.findall(r"^\s*runs-on:\s*(\S+)", txt, re.M),
                    ["ubuntu-slim"],
                )

    def test_quota_timeouts(self):
        values = {"collector": 4, "daily-opening": 2, "daily-results": 5}
        daily_budget = 0
        for name, path in PATHS.items():
            with self.subTest(name=name):
                txt = path.read_text(encoding="utf-8")
                self.assertEqual(
                    re.findall(r"^\s*timeout-minutes:\s*(\d+)", txt, re.M),
                    [str(values[name])],
                )
                daily_budget += (len({"collector": self.collector, "daily-opening": self.opening,
                                       "daily-results": self.results}[name]) // 7) * values[name]
        self.assertEqual(daily_budget, 65)

    def test_total_daily_starts(self):
        self.assertEqual((len(self.collector) + len(self.opening) + len(self.results)) // 7, 16)

    def test_workflow_contracts_unchanged(self):
        for name, path in PATHS.items():
            with self.subTest(name=name):
                txt = path.read_text(encoding="utf-8")
                for contract in ("workflow_dispatch:", "group: oranai-repo-writer",
                                 "cancel-in-progress: false", "contents: write", "timeout-minutes:"):
                    self.assertIn(contract, txt)

    def test_reject_bad_crons(self):
        for item in ("61 2 * * *", "0 24 * * *", "foo", "0 0 * * 7", "0 0 * * 5-1"):
            with self.subTest(item=item), self.assertRaises(ValueError):
                moments(item)

    def test_node24_action_commit_pins(self):
        """Four workflows must pin reviewed Node.js 24 actions by immutable SHA."""
        expected = {
            "actions/checkout": "3d3c42e5aac5ba805825da76410c181273ba90b1",  # v7.0.1
            "actions/setup-python": "6d4fd22b20465ccc0f7354476588e8df7c9ca0e0",  # v7.1.0
        }
        for path in [*PATHS.values(), BASE / '.github/workflows/schedule-offline-ci.yml']:
            with self.subTest(path=path.name):
                content = path.read_text(encoding='utf-8')
                found = re.findall(r'^\s*uses:\s*(actions/(?:checkout|setup-python))@([a-f0-9]{40})', content, re.M)
                self.assertEqual(len(found), 2)
                self.assertEqual(dict(found), expected)
                self.assertNotRegex(content, r'uses:\s*actions/(?:checkout|setup-python)@v\d')

    def test_offline_ci_is_read_only_and_bounded(self):
        content = (BASE / '.github/workflows/schedule-offline-ci.yml').read_text(encoding='utf-8')
        self.assertIn('contents: read', content)
        self.assertIn('runs-on: ubuntu-slim', content)
        self.assertIn('timeout-minutes: 4', content)
        self.assertIn('types: [synchronize]', content)
        self.assertIn('persist-credentials: false', content)
        self.assertNotIn('workflow_dispatch:', content)
        self.assertNotIn('  schedule:', content)
    def test_expects_exactly_three_existing_workflows(self):
        self.assertEqual(set(PATHS), {"collector", "daily-opening", "daily-results"})

if __name__ == "__main__":
    unittest.main()
