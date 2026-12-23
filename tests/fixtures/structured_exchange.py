import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import Mock

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.independent import Participant
from symposion.paths import PACKAGE


class StructuredExchangeTestCase(unittest.TestCase):
    def setUp(self):
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.keys = [p.corpus.search("pain")[0].id for p in self.roster]
        self.client = Mock(model="fixture")
        self.out, self.err = StringIO(), StringIO()
        for stream in (redirect_stdout(self.out), redirect_stderr(self.err)):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
