# AGENTS.md

This repository is maintained by a single maintainer. Follow these guidelines when assisting with changes.

## Contribution & PR Expectations

- **Surface questions & trade-offs first:** If a change involves design ambiguity, assumptions, or notable trade-offs, list them clearly at the very top of any drafted PR description or comment. Keep trade-offs brief and scannable.
- **Keep summaries concise:** Draft short, direct summaries stating *what* changed and *why*. Avoid verbose, boilerplate-heavy LLM prose.
- **Match existing conventions:** Follow the repository's current style, idioms, and structure. Keep diffs minimal and focused on the task.
- **AI attribution:** Use an `Assisted-by: <tool>` trailer for AI-assisted commits. Do not list AI tools as co-authors.
- **Flag incomplete work:** If tests aren't run or the approach needs early feedback, explicitly note that and suggest marking the PR as a draft (`WIP`).

## Verification

Before considering a change complete, run relevant testing, which can be as simple as building the image locally and running a container with the image and appropriate environment variables. There are tests run as part of the automated builds in [tests](tests/), but they are purposely not exhaustive since more tests there will slow down the build process. If you are unsure whether a change is complete, ask for feedback in a draft PR.