CREATE OR REPLACE PROCEDURE delete_survey(p_survey_id integer) LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM survey_answers WHERE survey_id = p_survey_id;
  DELETE FROM survey_results WHERE survey_id = p_survey_id;
  DELETE FROM survey_questions WHERE survey_id = p_survey_id;
  DELETE FROM surveys WHERE id = p_survey_id;
END $$;
