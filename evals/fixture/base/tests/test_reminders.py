import unittest

from app.db import connect, migrate
from app.jobs import send_reminders


class Mailer:
    def __init__(self):
        self.sent = []

    def send(self, address, subject):
        self.sent.append(address)


class SendRemindersTest(unittest.TestCase):
    def test_pending_recipients_are_mailed_once(self):
        connection = connect()
        migrate(connection)
        connection.execute("INSERT INTO surveys (id, title, created_at) VALUES (1, 'Spring', '2026-01-01')")
        connection.execute("INSERT INTO survey_recipients (id, survey_id, email) VALUES (1, 1, 'a@example.invalid')")
        mailer = Mailer()
        send_reminders.run(connection, mailer, 1)
        send_reminders.run(connection, mailer, 1)
        self.assertEqual(mailer.sent, ["a@example.invalid"])
