### Task 4: Prompts (Markdown Prompt Files)

**Files:**
- Create: `prompts/generator.md`
- Create: `prompts/reflector.md`
- Create: `prompts/curator.md`

**Content (from plan):**

**generator.md:** Prompt telling the LLM to execute a task using Playbook bullets. Output JSON with `answer`, `trajectory_steps`, `used_bullet_ids`. Template variables: `{bullets}`, `{task}`.

**reflector.md:** Prompt telling the LLM to analyze trajectories for root causes. Must ask for: error location → root cause mechanism → correct method → generalizable lesson. Tag each bullet helpful/harmful/neutral. Output JSON with `bullet_tags`, `root_cause`, `lesson`, `correct_approach`, `confidence`. Template variables: `{used_bullets}`, `{task}`, `{trajectory}`, `{feedback}`.

**curator.md:** Prompt telling the LLM to propose local delta operations (ADD/UPDATE/DELETE/MERGE). Explicitly say "Do NOT regenerate the entire Playbook." Check for duplicates. Template variables: `{playbook}`, `{reflection}`.

Special note: template variable in generator.md is `{bullets}` (plural, not `{bullet}`).