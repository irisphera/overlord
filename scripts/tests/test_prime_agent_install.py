import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETUP = ROOT / "setup.sh"
VERSION = "0.10.0"
# Like the real binary, the fixture finds its assets through the published link.
EXECUTABLE = rb"""#!/bin/sh
set -eu
[ "${FIXTURE_EXEC_FAIL:-0}" = 0 ] || exit 92
case "$1" in
  --version) cat "$(dirname "$(readlink -f "$0")")/version" ;;
  *) exit 93 ;;
esac
"""


class PrimeAgentInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.release = self.root / "release"
        self.release.mkdir()
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("PRIME_AGENT_", "FIXTURE_", "XDG_"))}
        self.env.update(HOME=str(self.root), PRIME_AGENT_VERSION=VERSION,
                        FIXTURE_ROOT=str(self.root), FIXTURE_RELEASE=str(self.release))
        self.publish_release()

    def publish_release(self, version=VERSION):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for name, mode, data in (("prime-agent", 0o755, EXECUTABLE),
                                     ("version", 0o644, f"{version}\n".encode()),
                                     ("prime-agent-runtime/pyproject.toml", 0o644, b"[project]\n")):
                member = tarfile.TarInfo(name)
                # Upstream archives retain CI owner IDs. Use an unmapped ID to also
                # exercise the rootless-container failure with real GNU tar.
                member.uid = member.gid = 1001380000
                member.mode = mode
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        sums = []
        for arch in ("x64", "arm64"):
            name = f"prime-agent-{VERSION}-linux-{arch}.tar.gz"
            (self.release / name).write_bytes(buffer.getvalue())
            sums.append(f"{hashlib.sha256(buffer.getvalue()).hexdigest()}  {name}\n")
        (self.release / "SHA256SUMS").write_text("".join(sums))

    def shell(self, code, *, env=None):
        # Keep the actual installer, checksum and version checks, moves, and
        # cleanup. Replace only network access and system paths.
        harness = r"""
source "$1"
root="$2"
definition="$(declare -f install_prime_agent)"
eval "${definition//\/opt\/overlord/$root}"
mkdir -p "$root/published"
download() { printf '%s\n' "$1" >> "$FIXTURE_ROOT/downloads"; cp "$FIXTURE_RELEASE/${1##*/}" "$2"; }
publish_binary() { ln -sfn "$1" "$root/published/$2"; }
""" + code
        return subprocess.run(["bash", "-eu", "-c", harness, "_", str(SETUP), str(self.root)],
                              input="", text=True, capture_output=True, env=env or self.env, timeout=15)

    def downloads(self):
        path = self.root / "downloads"
        return path.read_text().splitlines() if path.exists() else []

    def assert_clean_stage(self):
        self.assertEqual(list(self.root.glob(".prime.*")), [])

    def assert_not_published(self):
        self.assertEqual(list(self.root.glob("prime-agent-*")), [])
        self.assertEqual(list((self.root / "published").iterdir()), [])
        self.assert_clean_stage()

    def test_install_publishes_payload_and_reuses_distribution(self):
        result = self.shell(r"""
install_prime_agent
rm "$root/published/prime-agent"
install_prime_agent
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.downloads()), 2)
        distribution = self.root / f"prime-agent-{VERSION}"
        published = self.root / "published/prime-agent"
        self.assertEqual(published.resolve(), distribution / "prime-agent")
        self.assertTrue(os.access(published, os.X_OK))
        self.assertEqual({p.name for p in distribution.iterdir()},
                         {"prime-agent", "version", "prime-agent-runtime"})
        self.assert_clean_stage()

    @unittest.skipUnless(os.geteuid() == 0, "archive ownership regression requires root (use rootless Podman)")
    def test_archive_keeps_installer_ownership_not_upstream_ids(self):
        result = self.shell("install_prime_agent")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        distribution = self.root / f"prime-agent-{VERSION}"
        for path in distribution.rglob("*"):
            self.assertEqual((path.stat().st_uid, path.stat().st_gid), (0, os.getegid()), str(path))
        self.assert_clean_stage()

    def test_unverified_or_unusable_release_is_not_published_and_can_be_retried(self):
        sums = self.release / "SHA256SUMS"
        verified = sums.read_text()
        cases = (
            ("checksum mismatch", lambda: sums.write_text(verified.replace(verified[:64], "0" * 64)), {}),
            ("archive missing from SHA256SUMS", lambda: sums.write_text(""), {}),
            ("missing download", lambda: None, {"PRIME_AGENT_VERSION": "0.10.1"}),
            ("wrong version", lambda: self.publish_release("0.0.0"), {}),
            ("binary fails", lambda: None, {"FIXTURE_EXEC_FAIL": "1"}),
        )
        for name, prepare, overrides in cases:
            with self.subTest(name):
                self.publish_release()
                prepare()
                result = self.shell("install_prime_agent", env=dict(self.env, **overrides))
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assert_not_published()
        self.publish_release()
        result = self.shell("install_prime_agent")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_clean_stage()

    def test_incomplete_existing_distribution_is_not_overwritten(self):
        distribution = self.root / f"prime-agent-{VERSION}"
        distribution.mkdir()
        sentinel = distribution / "keep"
        sentinel.write_text("existing files\n")
        result = self.shell("install_prime_agent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incomplete installation exists", result.stderr)
        self.assertEqual(sentinel.read_text(), "existing files\n")
        self.assertEqual(list((self.root / "published").iterdir()), [])
        self.assertEqual(self.downloads(), [])
        self.assert_clean_stage()

    def test_existing_wrong_version_is_not_republished(self):
        result = self.shell("install_prime_agent")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        published = self.root / "published/prime-agent"
        (published.resolve().parent / "version").write_text("0.0.0\n")
        published.unlink()
        result = self.shell("install_prime_agent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version mismatch", result.stderr)
        self.assertFalse(published.is_symlink())
        self.assertEqual(len(self.downloads()), 2)
        self.assert_clean_stage()

    def test_standalone_prime_version_matches_manifest(self):
        manifest = dict(line.split("=", 1) for line in (ROOT / "config/tool-versions.env").read_text().splitlines())
        result = self.shell('unset PRIME_AGENT_VERSION; VERSION_FILE=""; load_tool_versions; printf "%s" "$PRIME_AGENT_VERSION"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, manifest["PRIME_AGENT_VERSION"])


if __name__ == "__main__":
    unittest.main()
