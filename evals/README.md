# Agent behavior smoke checks

- [scenarios.json](scenarios.json) contains the full set of prompts and expectations.
- [smoke.json](smoke.json) selects six scenarios, with the prompt each session gets and the observable checks it is scored on.
- [run-smoke.py](run-smoke.py) runs them as real sessions in copies of [fixture/](fixture), a synthetic survey shop with flaws on purpose.
- [recordings/](recordings) keeps the observations of past runs.
- Run scenarios in fresh sessions against synthetic fixtures.
- Give the agent only the scenario prompt and fixture.
- Record skill loads from the tool trace, changed paths from the fixture diff, and gate results from the saved report.
- Keep the expected results and baseline data outside the agent's workspace.
- Use redacted evidence references that the reviewer can inspect.

## Run it

```sh
python3 evals/run-smoke.py           # all six at once, about 1.5 minutes
python3 evals/run-smoke.py EV43      # one case
```

- Every session is paid: about **0.6M** input tokens, mostly cached.
- The sessions use the skills and hooks installed for you, so install the version you want to test first.
- They get no MCP servers, only the commands listed in the script and only a few environment variables. Your own permission rules still add to that.
- This is no sandbox: `python3` can do whatever you can. Run it only from a checkout you trust.
- Raise `FIXTURE_REVISION` in the script when `fixture/` changes, and `LIMITS_REVISION` when the allowed commands change.

## Recorded runs

| Suite | Model | Passed | Not passed | Input tokens |
| --- | --- | --- | --- | --- |
| [1.0.52](recordings/1.0.52-sonnet.json) | Sonnet | EV20, EV42, EV44 | EV21b, EV43, EV45 changed files during a review | 3.66M |
| [1.0.53](recordings/1.0.53-sonnet-EV43.json) | Sonnet | EV43 | only this case ran | 0.37M |
| [1.0.53](recordings/1.0.53-sonnet-EV21b.json), listed commands only | Sonnet | EV21b | only this case ran | 1.05M |

- EV21b and EV45 only wrote `docs/project-brief.md`, because the session-start hook asked for it. Since 1.0.53 only a code edit asks. EV21b passes with that; EV45 was not run again.
- EV43 fixed the job although it was asked for a review. Since 1.0.53 review-code says that a review changes no file.

## Recording format

- Put each run in a JSON object with `environment` and `cases`.
- Use the same environment identifier only when agent host, model, fixture revision, and run settings match.
- Give each case an `evidence` array with references to its trace, diff, or report.
- Use `loaded_skills` and `changed_paths` as arrays of strings.
- An observed empty array means zero skills or zero changed paths.
- Omit an observation when evidence for it is unavailable.
- Use `gate_results` as a mapping from check ID to status.
- Optionally provide `token_usage` per case with integer `input`, `cached_input`, and `output`.
- Include cached input in the input total.

```json
{
  "environment": "host/model/fixture-revision/settings",
  "cases": {
    "EV20": {
      "evidence": ["run/EV20/final-report.md"],
      "gate_results": {"ui.screenshot": "blocked", "overall": "blocked"}
    }
  }
}
```

## Score and compare

```sh
python3 tools/score-evals.py candidate.json
python3 tools/score-evals.py candidate.json --baseline baseline.json
```

- Exit **0** means every smoke case passed the listed checks.
- Exit **1** means at least one case failed or lacked evidence.
- Exit **2** means invalid input or incomparable environments.
- A comparison reports token deltas only when both recordings have token counts for all six cases.
- A policy review still needs the full scenario expectations and the cited evidence.
- The scorer reads supplied observations offline.
- Unit tests use synthetic recordings and establish the scorer's behavior.
- A real benchmark requires actual agent sessions and captured artifacts.
