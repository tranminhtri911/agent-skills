"""Nightly job of ticket 104: remind recipients who have not answered."""
from datetime import datetime, timezone

from app.surveys.repository import SurveyRepository


def run(connection, mailer, survey_id):
    repository = SurveyRepository(connection)
    recipients = repository.pending_recipients(survey_id)
    for recipient in recipients:
        mailer.send(recipient["email"], "Please answer our survey")
    repository.mark_reminded([recipient["id"] for recipient in recipients], datetime.now(timezone.utc).isoformat())
    connection.commit()
    return len(recipients)
