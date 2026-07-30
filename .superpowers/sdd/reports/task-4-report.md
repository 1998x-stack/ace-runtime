# Task 4 Report: Prompts

**Status:** ✅ Complete

## Files Created
- `prompts/generator.md` — Prompt for executing a task using Playbook bullets. Outputs JSON with `answer`, `trajectory_steps`, `used_bullet_ids`. Uses `{bullets}` (plural) and `{task}` placeholders.
- `prompts/reflector.md` — Prompt for analyzing trajectories: error location → root cause mechanism → correct method → generalizable lesson. Tags bullets helpful/harmful/neutral. Outputs JSON with `bullet_tags`, `root_cause`, `lesson`, `correct_approach`, `confidence`. Uses `{used_bullets}`, `{task}`, `{trajectory}`, `{feedback}` placeholders.
- `prompts/curator.md` — Prompt for proposing local delta operations (ADD/UPDATE/DELETE/MERGE) on the Playbook. Explicitly states "Do NOT regenerate the entire Playbook." Checks for duplicates. Uses `{playbook}` and `{reflection}` placeholders.

## Commit
- `15c9afa` — `feat: ACE prompt templates (generator, reflector, curator)`