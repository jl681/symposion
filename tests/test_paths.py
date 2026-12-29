import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion import paths

from tests import CHECKOUT


class PathTests(unittest.TestCase):
    def test_workspace_root_and_bundled_data(self):
        if paths.PACKAGE == (CHECKOUT / "src" / "symposion").resolve():
            self.assertEqual(paths.ROOT, CHECKOUT)
            self.assertTrue((paths.ROOT / "pyproject.toml").is_file())
        else:
            self.assertEqual(paths.ROOT, Path.cwd())
        self.assertEqual(paths.DATA, paths.PACKAGE / "data" / "mill")
        self.assertTrue(any(paths.DATA.glob("*.jsonl")))

    def test_find_root_ignores_installed_package_in_project_venv(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            (root / "pyproject.toml").write_text("", encoding="utf-8")
            installed = root / ".venv/lib/python3.12/site-packages/symposion"
            installed.mkdir(parents=True)
            self.assertEqual(paths._find_root(installed), Path.cwd())
            source = root / "src" / "symposion"
            source.mkdir(parents=True)
            self.assertEqual(paths._find_root(source), root.resolve())
