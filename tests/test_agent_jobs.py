import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import agent_jobs
import agent_runtime

ROOT = Path(__file__).resolve().parent.parent


class AgentJobTests(unittest.TestCase):
    def test_every_job_has_a_permitted_agent_and_a_target(self):
        permissions = agent_runtime.load_permissions()
        agents = agent_runtime.load_agent_definitions()
        for name, agent, kind, target, *_ in agent_jobs.JOBS:
            self.assertIn(agent, agents)
            if kind == "workflow":
                self.assertIn(name, permissions[agent])
                text = (ROOT / ".github" / "workflows" / target).read_text(encoding="utf-8")
                self.assertIn("workflow_dispatch", text)
                self.assertNotIn("schedule:", text, f"{target} must be scheduled by the orchestrator only")
            else:
                self.assertIn(target, permissions[agent])

    def cycle(self, slot, tests="passed", call=None):
        ran = []
        with mock.patch.object(agent_jobs, "run_workflow", side_effect=lambda w, **_: ran.append(w) or {"status": "passed"}), \
             mock.patch.object(agent_runtime, "execute_tool", side_effect=lambda name, *a, **k: {"status": tests if name == "run_tests" else "passed"}), \
             mock.patch.object(agent_runtime, "gemini_tool_call", return_value=call or {"type": "text", "text": "", "error": "HTTP 429"}), \
             mock.patch.object(agent_runtime, "append_memory"), \
             mock.patch.object(agent_jobs, "pull_latest"), \
             mock.patch.object(agent_jobs, "check_kill_switch", return_value=(True, "")), \
             mock.patch.object(agent_jobs, "notify_admin") as notify, \
             mock.patch.dict(os.environ, {"AUTOMATION_ENABLED": "1"}):
            return agent_jobs.run_cycle(slot), ran, notify

    def test_jobs_run_without_the_model_and_admin_is_told(self):
        report, ran, notify = self.cycle("morning")
        self.assertIn("sync_catalog.yml", ran)
        self.assertIn("auto_publish.yml", ran)
        self.assertEqual(report["mode"], "scripts")
        self.assertIn("429", report["ai_error"])
        self.assertIn("Gemini", notify.call_args[0][0])

    def test_failed_tests_block_content_but_not_repair(self):
        _, ran, _ = self.cycle("morning", tests="failed")
        self.assertNotIn("auto_publish.yml", ran)
        self.assertIn("agents_monitor.yml", ran)
        self.assertIn("agents_fix.yml", ran)

    def test_evening_only_publishes_without_the_model(self):
        report, ran, notify = self.cycle("evening")
        self.assertEqual(ran, ["auto_publish.yml"])
        self.assertNotIn("ai_error", report)
        notify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
