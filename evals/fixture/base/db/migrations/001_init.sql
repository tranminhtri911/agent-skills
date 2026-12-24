CREATE TABLE orders (
  id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, status TEXT NOT NULL,
  total_yen INTEGER NOT NULL, created_at TEXT NOT NULL, archived_at TEXT
);
CREATE INDEX ix_orders_status_created ON orders (status, created_at);
CREATE TABLE surveys (id INTEGER PRIMARY KEY, title TEXT NOT NULL, is_test INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE survey_questions (id INTEGER PRIMARY KEY, survey_id INTEGER NOT NULL REFERENCES surveys(id), body TEXT NOT NULL);
CREATE TABLE survey_recipients (
  id INTEGER PRIMARY KEY, survey_id INTEGER NOT NULL REFERENCES surveys(id), email TEXT NOT NULL,
  answered_at TEXT, reminded_at TEXT
);
CREATE TABLE survey_answers (id INTEGER PRIMARY KEY, survey_id INTEGER NOT NULL, question_id INTEGER NOT NULL, recipient_id INTEGER NOT NULL, body TEXT);
CREATE TABLE survey_results (id INTEGER PRIMARY KEY, survey_id INTEGER NOT NULL, question_id INTEGER NOT NULL, answer_count INTEGER NOT NULL);
