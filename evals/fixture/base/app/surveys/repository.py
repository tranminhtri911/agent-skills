"""Survey queries."""


class SurveyRepository:
    def __init__(self, connection):
        self.connection = connection

    def result_list(self):
        """One row per survey for the aggregate result list."""
        return self.connection.execute(
            "SELECT s.id, s.title, s.is_test, COALESCE(SUM(r.answer_count), 0) AS answers "
            "FROM surveys s LEFT JOIN survey_results r ON r.survey_id = s.id "
            "GROUP BY s.id ORDER BY s.created_at DESC").fetchall()

    def pending_recipients(self, survey_id):
        return self.connection.execute(
            "SELECT id, email FROM survey_recipients WHERE survey_id = ? AND answered_at IS NULL AND reminded_at IS NULL",
            (survey_id,)).fetchall()

    def mark_reminded(self, recipient_ids, reminded_at):
        self.connection.executemany("UPDATE survey_recipients SET reminded_at = ? WHERE id = ?",
                                    [(reminded_at, recipient_id) for recipient_id in recipient_ids])
