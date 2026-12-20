import json
import unittest
from contextlib import redirect_stdout
from io import StringIO

from symposion.cli import main


class CliTests(unittest.TestCase):
    def invoke(self, *args):
        with redirect_stdout(StringIO()) as output:
            main(args)
        return output.getvalue()

    def test_search_then_read_bundled_passage(self):
        hit, = json.loads(self.invoke("search", "opinion", "--top-k", "1"))
        passage = json.loads(self.invoke("read", hit["id"]))
        self.assertIn("opinion", passage["text"])

    def test_offline_run(self):
        self.assertIn("Step 5", self.invoke("run"))

    def test_preview(self):
        request = json.loads(self.invoke("policy", "--preview"))
        self.assertEqual(request["tools"][0]["function"]["name"], "read")
