# Technical architecture — Phase 5

## Responsibilities

The React client owns page rendering, navigation, local form state, charts, and typed API requests. Flask owns request validation, account authentication, profile, assessment, skill-gap and roadmap persistence, assessment selection/scoring, skill-gap calculation, deterministic roadmap generation, and REST responses. SQLAlchemy owns the database mapping. The client never stores passwords, session tokens, answer keys, or profile data as a substitute for the backend.

## Data model

- **User** stores a normalized unique email and a Werkzeug `scrypt` password hash.
- **AuthSession** stores a SHA-256 hash of a random opaque session token, its expiration, and a CSRF token. The raw authentication token is sent only as an HttpOnly cookie.
- **StudentProfile** has a one-to-one relationship to a user and holds personal, education, career, and learning-preference fields. Career interests, company targets, and available weekdays are JSON lists.
- **Skill** belongs to a profile and stores a unique per-profile name, category, and proficiency level. Profile writes reject duplicate skill names case-insensitively.
- **LearningPath** belongs to a student and points to the exact source `SkillGapAnalysis`. It stores schedule settings, starting profile, target requirement snapshots, and engine metadata. **LearningPathPhase** groups prerequisite waves; **LearningPathItem** snapshots per-skill evidence, target, gap, priority, status and rationale. Objectives, exercises, and checkpoints are normalized child rows. **LearningPathProgress** records each student-reported progress change.
- **AssessmentQuestion** stores a stable-ID curated bank item, its options, answer key, explanation, topic, difficulty, and source marker. Startup inserts missing bank items without overwriting existing IDs.
- **AssessmentAttempt** belongs to a student profile and records skill, timer, adaptive state, and status. **AssessmentAnswer** joins a served question to its attempt with stable order and saved selection; a unique constraint prevents repeat questions.
- **AssessmentResult** stores marks, accuracy, proficiency and the threshold snapshot used at scoring time. **AssessmentTopicPerformance** stores per-topic aggregates, and **SkillProficiencyHistory** records each submitted baseline.
- **CareerRole** and **CareerRequirement** store curated career roles and their requirement mappings: target score (0–100), importance weight (1–5), recommended priority, rationale, skill category, and dependencies.
- **StudentProfile.target_career_id** saves the student's selected role. **SkillGapAnalysis** stores owner, role/title snapshot, weighted coverage, evidence coverage, source attempt IDs, and analysis time. **SkillGapResult** snapshots each skill score, target, gap, priority, evidence state, topic scores, explanation, rationale, and suggested next action so history remains interpretable if the live catalog later changes.
- **RagSource** stores one allowlisted public source URL, title, source domain, skill tags, license attribution, and sync status. **RagChunk** stores a chunk, its content hash, embedding vector, and embedding-model identifier. SQLite FTS5 indexes chunk text for hybrid lexical/vector retrieval; other configured database dialects use embedding similarity. Student data is not part of the shared RAG index; a bounded owner-scoped roadmap and skill-gap summary may be supplied to the configured model for personalized answers.

Deleting a user cascades to its profile, skills, assessment attempts, analysis history, and authentication sessions. SQLite receives idempotent startup migrations: the existing additive profile migration, a nullable `target_career_id` column/index for existing profiles, and `create_all` for the Phase 3/4 tables. Career roles and requirements are idempotently seeded without rewriting assessment question IDs. Existing user, profile, skill, and assessment records are preserved.

The Phase 5 migration adds roadmap snapshot/settings columns to the original Phase 1 roadmap tables without dropping existing rows. `create_all` creates normalized phase, objective, exercise, checkpoint and progress-event tables. Roadmap snapshots are append-only across generation and regeneration. Updating schedule settings changes the estimate only; generated module content and source-analysis snapshot are retained.

## API contract

### Authentication and request security

The browser receives a random opaque session token in an HttpOnly, SameSite=Lax cookie. Only its SHA-256 hash is stored in SQLite. Sessions expire after 14 days by default and logout revokes the current server-side session. Passwords are hashed with Werkzeug's scrypt implementation and never returned by an API.

Authenticated writes require the per-session `X-CSRF-Token` returned by `GET /api/auth/session` (or by register/login). API fetches include cookies. The local Vite proxy keeps browser requests same-origin during development; Flask-CORS is configured for explicit local origins when using a separate origin. Set `SESSION_COOKIE_SECURE=true` when serving over HTTPS. Private API responses use `Cache-Control: no-store`.

### API

- `POST /api/auth/register` validates input, normalizes email, creates the user and empty profile, and starts a session. Duplicate email returns 409.
- `POST /api/auth/login` validates credentials and starts a session. Invalid credentials return a generic 401 response.
- `POST /api/auth/logout` validates session and CSRF token, revokes the server session, and clears the cookie.
- `GET /api/auth/session` returns current login state and the CSRF token needed after a page reload.
- `GET /api/profile` returns the authenticated user's profile.
- `PUT /api/profile` validates and persists the complete profile and skill list.
- `GET /api/health` checks Flask and database availability.
- `GET /api/assessments/skills` returns the curated catalog and the current student's latest score/proficiency by skill.
- `POST /api/assessments/start` begins or resumes a timed assessment. Duration is validated between 5 and 60 minutes.
- `GET /api/assessments/questions?attempt_id=...` returns only questions already served to the authenticated owner, without answer keys or explanations.
- `POST /api/assessments/answer` saves or revises one served answer and returns safe attempt state. It does not disclose correctness.
- `POST /api/assessments/submit` scores a submitted attempt and returns answer review. Repeat submission is idempotent.
- `GET /api/assessments/results`, `GET /api/assessments/results/<attempt_id>`, and `GET /api/assessments/history` return owner-scoped assessment records.
- `GET /api/assessments/skill-analysis` returns measured latest-per-skill aggregates for the dashboard. An empty assessment history returns a null overall accuracy and no invented data.
- `GET /api/careers` and `GET /api/careers/<career_id>` return the authenticated career catalog and requirement mappings.
- `POST /api/skill-gap/analyze` validates a career ID, scores the authenticated student's eligible assessment evidence and secondary profile skills, persists a snapshot, and updates that profile's selected career.
- `GET /api/skill-gap/latest`, `GET /api/skill-gap/history`, and `GET /api/skill-gap/analysis/<analysis_id>` return only the current student's saved analyses.
- `GET /api/skill-gap/career-comparison?career_ids=...` compares two to four roles using the same current student's evidence without saving another analysis.
- `POST /api/roadmaps/generate` creates an owner-scoped roadmap from the selected career's latest saved skill-gap analysis.
- `GET /api/roadmaps`, `GET /api/roadmaps/latest`, and `GET /api/roadmaps/<id>` return the authenticated student's history or snapshot.
- `PUT /api/roadmaps/<id>/settings` recalculates time estimates without changing modules; `POST /api/roadmaps/<id>/regenerate` creates a new snapshot.
- `GET /api/roadmaps/<id>/progress` returns the saved progress summary and recent progress events. `POST /api/roadmaps/<id>/progress` updates a skill module and records an event.
- `GET /api/resources/status` returns whether the shared approved-source index is ready and its source/chunk counts.
- `POST /api/resources/chat` requires authentication and CSRF validation. It accepts a bounded learning question and returns a grounded answer with source/license citations; it never exposes or stores a student's chat history.

## Local development

Vite serves the client on port 5173 and proxies `/api` to Flask on port 5000. Flask-CORS permits the configured local origin for non-proxied setups. SQLite is the zero-configuration local database; `DATABASE_URL` allows replacing it without changing model code.

## Decisions and boundaries

- The application factory keeps configuration and setup testable and avoids import-time global app state.
- The optional learning assistant is a separate RAG path. It uses SQLite FTS5 and Ollama-generated local embeddings by default, then passes top-ranked excerpts to a local Ollama chat model. `RAG_PROVIDER=openai_compatible` supports a later server-side API key and configurable OpenAI-compatible embedding/chat endpoints. The default local path has no provider/API fees; the app never starts model downloads or external source fetches during API startup.
- Source ingestion is an explicit backend CLI operation (`python sync_rag_sources.py`) over a fixed allowlist in `backend/app/rag/sources.py`. It enforces HTTPS, exact-host redirects, response-size limits, preserves license attribution, and records the last sync state. Schedule this command through the operating system/deployment scheduler rather than starting an in-process scheduler in each Flask worker.
- Retrieval combines cosine similarity over locally generated embeddings with FTS5 lexical matching. Chunks are re-embedded when the configured embedding model changes. Technical answers require relevant retrieved excerpts and citations. Personal roadmap, gap, and assessment-statistics questions may use the latest saved learner records even when no document passage matches. The bounded context includes current roadmap progress, priority/evidence labels, aggregate baseline scores, and weak topic names; it excludes raw quiz answers and mock-practice results. Missing or stale evidence is explicitly distinguished from a measured skill gap, and score calculations remain deterministic in the assessment engine.
- The Phase 3 assessment engine uses a hand-authored fixed question bank and deterministic rules: it begins at beginner and moves one difficulty level after two consecutive correct or incorrect answers. It selects unused questions with a nearest-level fallback. This is rule-based adaptive assessment, not machine learning or an LLM.
- Proficiency bands default to beginner <40%, developing 40–<70%, intermediate 70–<85%, and advanced >=85%; thresholds are configurable and snapshotted per result. Score accuracy uses awarded marks over marks for questions served; served unanswered questions count as zero, while unserved questions are excluded.
- Answer keys and explanations stay server-side until an attempt is submitted. Attempts and result endpoints enforce student ownership; mutating assessment endpoints require the existing CSRF token.
- Role coverage is `100 × (1 - Σ(gap × weight) / Σ(target score × weight))` over currently eligible assessed requirements only. Assessment coverage separately reports eligible evidence weight divided by total role requirement weight. Unassessed/stale requirements are excluded from coverage, have `null` current score/gap, and enter `Assessment Required`; they are never assigned zero.
- A complete assessment must be submitted, non-expired, have all 15 target questions served, and have all 15 answered. The latest eligible attempt is primary; older valid attempts support score-change comparisons. Evidence older than `SKILL_GAP_REASSESS_AFTER_DAYS` (180 by default), or followed by a newer incomplete/expired result, remains visible but is excluded from current coverage and asks for reassessment.
- Career weights are on a curated 1–5 scale. Gap bands are 40+ critical, 25–39.99 high, 10–24.99 moderate, 0.01–9.99 low, and zero meets requirement. Missing/stale data is Assessment Required. Ranking uses weighted gap divided by five, plus 8 for foundational gaps, 10 for reassessment, and 4 for unmet prerequisites; unassessed ranking is weight × 20 plus 8 if foundational. These deterministic rules are application recommendations, not hiring standards.
- The analysis service is deterministic. It uses assessment accuracy and topic performance, latest-versus-previous score history, and self-reported skills only as context. RAG does not change career analysis, assessment scoring, or roadmap generation.
- `POST /api/roadmaps/quick-start` maps a free-text goal only to one unambiguous active catalog role, then persists the goal, skill-gap analysis, and first roadmap in one transaction. Baseline assessment submission refreshes the selected career analysis; it does not silently replace a learner's roadmap snapshot or erase its progress.
- Assessment attempts carry an `is_practice` flag. Practice uses curated questions and produces a reviewable score, but is filtered out of baseline analytics, skill-gap evidence, proficiency history, and roadmap-completion evidence. The progress UI reports repeat-skill score changes and makes clear that different skill tests are not a single standardized exam.
- The roadmap service selects all current gaps and missing/stale evidence, then recursively includes required prerequisite skills. A Kahn-style dependency-wave ordering prevents downstream modules from preceding their prerequisites; priority score sorts skills inside each wave. Cycles fail with a validation error.
- For a current assessed skill, effort is `gap × 0.30 hours × importance weight / 3`, adjusted by 0.65 for soft skills and 1.1 for foundational skills, then clamped to 2–36 hours. Prerequisite review uses a small fraction of that estimate; assessment and evidence-review steps use fixed planning estimates. These rules are versioned in generation metadata and explained in saved settings.
- A roadmap item's numeric score and gap are copied only when Phase 4 marks evidence `current`. Stale or unassessed skills have null numeric values. Available quizzes create assessment steps; skills without an in-app quiz create evidence-review steps. Completion of an assessment item requires a full, submitted, non-expired assessment after the roadmap was created; completion of dependent items requires prerequisites marked complete.
- No external course URLs or recommendations are generated in this phase. Exercises and practice prompts are curated local guidance, not endorsements of verified third-party resources.
- No hosted AI provider, API key, or paid service is required for the local RAG setup. Remote API providers are optional and may charge independently.
- `create_all` creates new tables; an idempotent additive migration upgrades the Phase 1 SQLite profile and skill tables. Introduce Alembic/Flask-Migrate before evolving deployed schemas further.
- The UI uses a dark-first visual system with a light/dark toggle; theme choice is stored in local storage.
- Third-party course/resource recommendations remain Phase 6. Neither assessment proficiency, career coverage, nor roadmap estimates are a certification, job-readiness guarantee, or probability of being hired.
