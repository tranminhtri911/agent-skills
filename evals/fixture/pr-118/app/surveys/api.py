"""HTTP handlers for surveys."""


def delete_survey(request, connection):
    """DELETE /surveys/<id>"""
    survey_id = request.path.split("/")[-1]
    connection.execute(f"CALL delete_survey({survey_id})")
    connection.commit()
    return {"status": "ok"}
