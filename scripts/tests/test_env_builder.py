import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
import unittest
from pathlib import Path

from overlord_py.env_builder import build_environment_plan


class EnvironmentBuilderTests(unittest.TestCase):
    def test_never_forwards_host_api_keys(self):
        plan = build_environment_plan(
            {"ANTHROPIC_API_KEY": "test-key", "OPENAI_API_KEY": "test-key"},
            home=Path("/tmp/home"),
            workspace_name="workspace",
        )

        self.assertFalse(any("test-key" in value for value in plan.exec_env_flags))


if __name__ == "__main__":
    unittest.main()
