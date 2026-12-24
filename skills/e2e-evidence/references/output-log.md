# Action log: example and line shapes (E2E-017)

For whoever writes `<task>/output.log`: a capture script, the main thread or a runner agent.

```
# E2E log · no75_1_stg · target https://stg.example.test · account tester01 · branch fix/no75_1 · times UTC
# cases 26 · steps 98

==== setup start 2026-12-04T01:22:26Z
01:22:33.000Z POST  /login → 302 {"login_id":"tester01","password":"***"}
01:31:49.000Z POST  /master/venues → 302 · CREATED venue 22 No75大ホール
==== setup end 2026-12-04T01:33:00Z · 10m34s

==== run 4 start 2026-12-04T01:45:58Z · full run TC01–TC26 · runner sonnet
====================================================================================================
[no75_1_stg-TC01] start 2026-12-04T01:45:59.381Z · run 4 · output
  お客様の表示例：SBF 9:00〜23:00
  Mẫu hiển thị của khách: SBF 9:00〜23:00
  Screens  : 案件登録, 見積書PDF
  Folder   : no75_1_stg-TC01_display-sample-0900-2300
  Step 01 start 01:46:00.237Z
    Action   : 案件登録を開き、ＳＢＦ、2028-02-28 09:00–23:00 を選ぶ。
    Expected : 会場料金 = 241,280円、合計（税込） = 265,408円
    01:46:00.237Z POST  /login → 302 {"login_id":"tester01","password":"***"}
    01:46:02.035Z POST  /bookings/calculate → 200 {"venue_id":1,"use_date":"2028-02-28"}
    01:46:03.050Z SHOT  step01_form-estimate.png
  Step 01 end 01:46:03.120Z · 2.9s
  Judge 01:46:20.410Z
    Step 01 [OK]
      Observed : 会場料金 241,280円
      Observed : 合計（税込） 265,408円
      Evidence : step01_form-estimate.png
[no75_1_stg-TC01] end OK 2026-12-04T01:46:21.002Z · 21.6s
====================================================================================================
==== run 4 end 2026-12-04T02:34:11Z · 48m13s · OK 26 · NG 0 · PARTIAL 0 · BLOCKED 0 · NOT_RUN 0
```

- **Blocks**, each with a start and an end line:
  - `==== setup` (before the cases), `==== run N` (end line with counts);
  - `[<case-id>]` (end line with the result), `Step NN`.
- **Operations** under their step, as they happen:
  - `GOTO` `CLICK` `FILL` `SELECT` `UPLOAD` `WAIT`; `GET`/`POST` with status and payload;
  - `SHOT` `FRAME` `PREPARE`; `CMD` with exit code; `DB` (local);
  - `CREATED` `UPDATED` `DELETED` with the id; `DEVIATION` `ERROR` `RETRY`.
- **Judge**, right after judging (E2E-019): per step `[OK|NG]`, one `Observed` per value, `Evidence`; an NG adds `Expected X / screen Y`.
- **A stop closes the open blocks**: `[<case-id>] stopped 2026-12-04T01:50:02Z · 3m10s · <what is needed>`.
- An NG reproduction (E2E-008) cites the log's lines.
