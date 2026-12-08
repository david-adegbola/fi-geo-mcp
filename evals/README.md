# Agent evaluation set

30 realistic questions that people ask about places in Finland, each with the tool calls
a capable agent should make. Use it to see whether a release still lets agents find and
use the right tools.

`questions.json` holds the questions. Each one has:

| Field | Meaning |
| --- | --- |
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
| --- | --- | --- |
| `make check` | Validates every reference call and checks that every tool is covered (`tests/test_evals.py`) | Every change |
| `make eval-live` | Runs every reference call against the real providers and reports errors and empty answers | Before each release |
| `make eval-meaning` | Runs the meaning checks in `meaning.json` against the real providers (offline cases also run in `make check`) | Before each release, and after changing how results are reported |
| `make eval-agent` | Gives each question to Claude with the server's tools and scores the calls | Before each minor or major release |

For `make eval-agent`, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. Or use
OpenRouter: set `OPENROUTER_API_KEY` in your shell or in `.env.local` (and leave
`ANTHROPIC_API_KEY` unset). The run then goes through OpenRouter's Anthropic-compatible
endpoint, and `--model claude-opus-5-5` is sent as `anthropic/claude-opus-5.5`; a model id
with a `/` is passed as is. A full run costs API credits (30 questions, up to 8 turns
each). Pass options through
`evals/run.py agent --model … --effort … --only q01,q09 --max-turns …`.
On the Anthropic API the run turns on server-side refusal fallbacks; OpenRouter does not
offer them. `provider` and `served_by` in the results show where and by which model each
question was answered.

A question passes when the agent calls every expected tool, or an allowed alternative,
near the expected place. The answer text is saved for review but not graded.

## Meaning checks

A call can return data and still mislead: a search that reports "none found" where the
source has no map, or a "1 km" search that returns sites 1.4 km away. `meaning.json` holds
12 realistic calls, each with assertions about what its answer must say. Each case has
`id`, `about` (what it protects), `tool` and `args`. Set `keys: "none"` to run the case on
a server without keys, and `offline: true` when it needs no network.

| Check in `expect` | Passes when |
| --- | --- |
| `status` | `result_status` is one of the listed values |
| `limitation` | some entry in `limitations` contains the text |
| `error` | the call fails with this error code |
| `equals` | the value at a dotted `path` equals `value` (`null` included) |
| `nonempty`, `contains` | the value at a path is non-empty, or is a list holding `value` |
| `unique` | no two items in `list` share the `keys` |
| `max_distance` | every item in `list` has a `distance_m` of at most `max_m` |
| `sorted_by_distance` | the items are nearest first |
| `all_have`, `all_null` | every item has (or lacks) `field`, which can be a dotted path |

Results are written to `results/<version>-<mode>.json`. Commit them with the release so
that changes between versions can be seen.
