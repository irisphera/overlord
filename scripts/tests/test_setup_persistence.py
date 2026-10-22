import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class SetupPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "selected"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), TARGET_HOME=str(self.home), SETUP_PROFILE="native")

    def configure(self, function):
        result = subprocess.run(
            ["bash", "-eu", "-c", 'source "$1"; ' + function, "_", str(ROOT / "setup.sh")],
            text=True, capture_output=True, env=self.env, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_shell_reruns_preserve_user_content_after_legacy_and_managed_blocks(self):
        path = self.home / ".zshrc"
        original = '# --- Overlord: persistent tool PATH ---\nexport PATH="$HOME/.local/bin:$PATH"\n\nexport PERSONAL_MARKER=keep-me\n'
        path.write_text(original)
        path.chmod(0o600)
        self.configure("ensure_node_shell_rc")
        path.write_text(path.read_text() + "export SECOND_MARKER=also-keep\n")
        self.configure("ensure_node_shell_rc")
        result = subprocess.run(["bash", "-c", '. "$1"; printf "%s %s" "$PERSONAL_MARKER" "$SECOND_MARKER"', "_", str(path)], text=True, capture_output=True, env=self.env)
        self.assertEqual((result.returncode, result.stdout), (0, "keep-me also-keep"), result.stderr)
        self.assertEqual(path.with_suffix(".bak").read_text(), original)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_configuration_survives_both_privilege_phase_transfers(self):
        definitions = subprocess.run(
            ["bash", "-c", 'source "$1"; declare -f', "_", str(ROOT / "setup.sh")],
            capture_output=True, text=True, check=True,
        ).stdout
        forwarded = subprocess.run(
            ["bash"], input=definitions + "\ndeclare -f\n",
            capture_output=True, text=True, check=True,
        ).stdout
        result = subprocess.run(
            ["bash", "-eu"], input=forwarded + "\nensure_node_shell_rc\n",
            capture_output=True, text=True, env=self.env, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('export PATH="/usr/local/bin:$HOME/.local/bin:$PATH"', (self.home / ".zshrc").read_text())

if __name__ == "__main__":
    unittest.main()
