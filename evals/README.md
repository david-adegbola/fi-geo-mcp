# Agent evaluation set

30 realistic questions that people ask about places in Finland, each with the tool calls
a capable agent should make. Use it to see whether a release still lets agents find and
use the right tools.

`questions.json` holds the questions. Each one has:

| Field | Meaning |
|---|---|
| `question` | What the person types (three are in Finnish or Swedish) |
| `persona` | Who asks it |
| `steps[].tool` | A tool the agent must call |
| `steps[].args` | A reference call, which must validate against the published schema |
| `steps[].alternatives` | Other tools that answer the step just as well |
| `steps[].tolerance_km` | How far the agent's location may be from the reference (default 2 km) |
| `steps[].point_check` | `false` when the location is not part of the test |
| `steps[].needs` | `nls` or `copernicus`: a key the live call needs |

## Running it

| Command | What it does | When |
|---|---|---|
| `make check` | Validates every reference call and checks that every tool is covered (`tests/test_evals.py`) | Every change |
| `make eval-live` | Runs every reference call against the real providers and reports errors and empty answers | Before each release |
| `make eval-agent` | Gives each question to Claude with the server's tools and scores the calls | Before each minor or major release |

For `make eval-agent`, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. A full
run costs API credits (30 questions, up to 8 turns each). Pass options through
`evals/run.py agent --model … --effort … --only q01,q09 --max-turns …`.
The run turns on server-side refusal fallbacks. `served_by` in the results shows which
model answered each question.

A question passes when the agent calls every expected tool, or an allowed alternative,
near the expected place. The answer text is saved for review but not graded.

Results are written to `results/<version>-<mode>.json`. Commit them with the release so
that changes between versions can be seen.
