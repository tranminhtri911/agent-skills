import unittest
from types import SimpleNamespace
from unittest import mock

from app.surveys.api import delete_survey


class DeleteSurveyTest(unittest.TestCase):
    def test_returns_ok(self):
        self.assertEqual(delete_survey(SimpleNamespace(path="/surveys/1"), mock.Mock()), {"status": "ok"})

    def test_calls_the_procedure(self):
        connection = mock.Mock()
        delete_survey(SimpleNamespace(path="/surveys/7"), connection)
        connection.execute.assert_called_once()
