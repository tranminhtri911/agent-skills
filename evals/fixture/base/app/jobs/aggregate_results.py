"""Nightly job: rebuild survey_results from survey_answers."""


def run(connection):
    connection.execute("DELETE FROM survey_results")
    connection.execute(
        "INSERT INTO survey_results (survey_id, question_id, answer_count) "
        "SELECT survey_id, question_id, COUNT(*) FROM survey_answers GROUP BY survey_id, question_id")
    connection.commit()
