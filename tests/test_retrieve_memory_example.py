import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from examples import retrieve_memory as demo


class RetrievalExampleTests(unittest.TestCase):
    def test_sample_cache_does_not_create_a_chat_database(self):
        encoder = Mock(cache_key="demo@1", side_effect=lambda q, texts: [[1, 0]] * (1 + len(texts)))
        with TemporaryDirectory() as tmp, patch.object(demo, "DEMO_DB", Path(tmp) / "demo.db"), \
                patch.object(demo, "SESSION_DB", Path(tmp) / "chat.db"), \
                patch.object(demo, "MultilingualE5", return_value=encoder), \
                patch("sys.argv", ["retrieve_memory.py", "--cache"]), redirect_stdout(StringIO()) as log:
            demo.main()
            demo.main()
            self.assertIn("Cache hits: 0 | New vectors: 4", log.getvalue())
            self.assertIn("Cache hits: 4 | New vectors: 0", log.getvalue())
            self.assertEqual(encoder.call_args.args[1], [])
            self.assertFalse(demo.SESSION_DB.exists())

    def test_missing_session_database_explains_how_to_create_it(self):
        with TemporaryDirectory() as tmp, patch.object(demo, "SESSION_DB", Path(tmp) / "chat.db"), \
                patch("sys.argv", ["retrieve_memory.py", "--session", "freedom", "--cache"]), \
                redirect_stderr(StringIO()) as log, self.assertRaises(SystemExit):
            demo.main()
        self.assertIn("--structured-memory", log.getvalue())
