# Submission

Deadline: 6 December 2026, 11:59 PM IST, on the Hack2Skill participant dashboard (Submissions, Prototype Submissions). Team: Langचेन (leader Nitya Arora).

## Form fields (all required)

| Field | Limit | What we put |
|---|---|---|
| Challenge | dropdown | Coding Task Factory |
| Prototype brief | 1024 characters | what the factory does, how tasks are validated, results in numbers |
| Technology stack | 1024 characters | languages, Harbor, Docker, models and tools used (all declared) |
| GitHub public repository link | URL with https | this repo, made public before submitting |
| Demo video link | URL | end-to-end pipeline run (unlisted YouTube or public Drive link) |
| Solution deck | PDF, max 5 MB | organiser template, filled in |

Deck template (organiser): https://docs.google.com/presentation/d/1fXZJ86GvJ-UnR4C7CkeWoTnzNqC7-gznV7efty8Su50/edit
Template sections: team name, problem statement, team leader; brief about the idea; opportunity (how it differs, how it solves the problem, USP); feature list; process flow or use-case diagram; wireframes (optional); architecture diagram; technologies; estimated cost (optional); anything else the hackathon asks for.

## Deliverables the guide asks for (inside the repo)

1. Runnable source code with full setup and run instructions.
2. Sample outputs: inspectable task packages tagged to their starting commit.
3. Validation evidence: test logs, run metrics, failure cases, documented manual fixes. Mutation testing strongly recommended.
4. Technical explanation: design decisions, assumptions, reused components, model choices, task variation strategy, every tool and model declared.
5. Walkthrough demo video of the pipeline end to end.

## Hard rules to respect

- Repo: exactly one of pallets/click, colinhacks/zod, open-source-parsers/jsoncpp (we use click).
- Base commit: a real, recent, stable commit (release tag ideal) where all existing tests pass; full 40-character hash in task.toml `base_commit`.
- Feature tasks or behaviour changes only; no bug fixes; never start from a modified repo; features must not exist upstream.
- 5 substantively different tasks from the one repo.
- Every task: instruction.md, solution/ (patch), tests/ (feature tests, tests/fail_to_pass.json, tests/pass_to_pass.json, runners), environment/ (Dockerfile at the base commit), task.toml.
- Harbor 0.25.x: nop run reward 0.0, oracle run reward 1.0.
- Out of scope: tasks that create or exploit vulnerabilities, malicious code, tests needing network or real credentials.
- Judges run the submission in a standard Docker environment; automated reliability beats manual fixes.

## Before submitting

- [ ] Repo public, README quick start works on a clean machine
- [ ] 5 task packages committed, each passing nop 0.0 and oracle 1.0, logs committed
- [ ] Technical explanation and declared tools/models
- [ ] Demo video uploaded, link opens logged out
- [ ] Deck exported to PDF under 5 MB
- [ ] Brief and tech stack texts under 1024 characters
- [ ] Submitted and confirmed on the dashboard
