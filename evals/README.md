# Agent behavior smoke checks

- [scenarios.json](scenarios.json) contains the full set of prompts and expectations.
- [smoke.json](smoke.json) selects six scenarios and scores the observable checks listed there.
- Run scenarios in fresh sessions against synthetic fixtures.
- Give the agent only the scenario prompt and fixture.
- Record skill loads from the tool trace, changed paths from the fixture diff, and gate results from the saved report.
- Keep the expected results and baseline data outside the agent's workspace.
- Use redacted evidence references that the reviewer can inspect.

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
