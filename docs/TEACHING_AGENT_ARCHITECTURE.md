# Smart Tutor teaching-agent architecture

The teaching path uses focused agents with defined inputs and outputs, coordinated by one server-side orchestrator. It does not blindly invoke every agent for every student action.

## Session flow

1. **Student profiler** — uses mastery and recent attempts to estimate level (1–3).
2. **Lesson selector** — honors a requested lesson; otherwise chooses the highest-priority non-mastered lesson from the study plan.
3. **Explainer** — produces a level- and style-adjusted explanation using the curriculum lesson as context.
4. **Explanation reviewer** — reviews AI-generated explanations. If an AI explanation cannot be reviewed, the orchestrator withholds it rather than displaying unreviewed generated text.
5. **Question generator / examiner** — creates or selects practice questions. The API response never includes the answer key.
6. **Grader** — grades submitted answers on the server.
7. **Mistake analyzer** — classifies errors and identifies weak skills.
8. **Remediation tutor** — re-explains weak skills in a different style.
9. **Adaptive-learning agent** — updates mastery and selects the next action.
10. **Study planner / progress tracker** — prioritizes lessons and reports progress.
11. **Parent-report agent** — creates diagnostic reports through the existing admin-only factory path.
12. **Safety guard** — Inola Cordon screens collected web pages for indirect prompt injection before the curriculum pipeline passes them to generative agents.
13. **Teaching orchestrator** — coordinates the initial learning session and records a session-level audit entry.

The specialized functions already present in `lib/agents.js` remain the implementation for grading, error analysis, remediation, planning and mastery. The new orchestrator composes them rather than duplicating their logic.

## API

- `GET /api/agents` — returns the existing agent registry and the teaching-agent contracts.
- `POST /api/teaching/session` — body: `{ "studentId": "...", "subjectId": "...", "lessonId": "optional", "style": "simple", "questionCount": 5 }`.
- Existing routes continue to own grading, chat, progress and parent reports.

## Privacy and safety boundaries

- Student identifiers and performance data stay on the server-side workflow; they are not sent to provider discovery or external search.
- The answer key remains server-side and is not returned by the teaching-session endpoint.
- The curriculum is the source of lesson context; the model may explain it but must not replace the source evidence.
- Inola Cordon is an optional source-screening layer. It is not a truth verifier. When configured but unavailable, the curriculum pipeline pauses rather than passing unscanned source text to generative agents.
- AI-generated explanations are withheld if the reviewer could not actually review them. A template explanation based on the stored curriculum can still be used.
- Agent calls and orchestration outcomes are recorded in `agent_runs`.

## Curriculum maintenance

The maintenance agent refreshes stored source pages, drafts updates with two exact quotations from independent domains, and validates the quotes against fetched page text. It creates a persistent proposal only. It never edits the live curriculum automatically.

Admin endpoints:
- `POST /api/admin/curriculum/maintenance/propose` with `{ "subjectId": "..." }`
- `POST /api/admin/curriculum/maintenance/:proposalId/approve` with optional `{ "reviewerNotes": "..." }`
- `POST /api/admin/curriculum/maintenance/:proposalId/reject` with optional `{ "reviewerNotes": "..." }`

Approval checks that the curriculum has not changed since the proposal was generated, then writes a new immutable curriculum version through the existing Neon curriculum store. Rejected, stale or failed proposals do not alter the live curriculum.
