# Bootweave agent instructions

Follow the [portable-check and target policy](docs/policy/verification.md#portable-checks-and-target-verification)
for source checks; OpenBSD native and integration gates remain separate.

Read root [policy.toml](policy.toml), every selected module and its prerequisites
before work. PROJECT remains the policy entry point; selection grants no authority.

Read [PROJECT](PROJECT.md), the pinned [Agent Temper core](.agent-temper/METHOD.md),
[README](README.md), [CONTRIBUTING](CONTRIBUTING.md), and the selected issue and its
comments before work. Agent Temper is platform/tool independent; PROJECT records
Bootweave's lasting local choices. Compatible stronger local contracts remain. Missing or conflicting required policy stops dependent work for
owner Q&A. Recorded answers persist; routine choices within accepted scope do not
need repeated approval.

## Work and review

GitHub Issues alone own live scope, priority, status, dependencies, approach and
handoff. Use the [delivery index](docs/engineering/backlog.md) and advisory
[task context](docs/engineering/agent-tasks.md). Select a finite ready outcome;
keep related design, implementation, fixes, checks, native qualification and
teardown in one branch and draft PR. A phase transition is not a new PR boundary.
Respect the recorded WIP limits and exceptions; do not take over another owner's
work or discard dirty files or evidence. Map acceptance to actual results and keep
unmet operational outcomes open. Do not create parallel work plans or status ledgers;
keep live approach/continuation in the issue. Retain linked Test Design and scoped
native run procedures as technical contracts.

Use `codex/` branches, signed Conventional Commits, genuine author DCO and existing
hooks. Separate agents may perform bounded read-only reviews of accepted work,
authorized by the owner on 2026-10-24 in #102. The subsequent routing selection
in PROJECT additionally permits bounded implementation delegation within accepted
scope and explicit ownership; native execution and merging retain existing gates. Leave PRs open for deliberate
maintainer approval; no automatic merge, release, service or live-network action.

## Product and safety

Bootweave is a public generic OpenBSD installer, independent of every consumer.
Keep product policy, service setup and runtime in the owning project. The selected
stock OpenBSD installer/packages plus small generic bootstrap direction in #5/#96
is not completed installer acceptance. Research is evidence until explicitly
adopted; implementation needs accepted scoped requirements/design/Test Design or
an authorized bounded research spike. Do not invent future schemas or services.

Preserve existing C99/POSIX contracts and prefer OpenBSD base tools. Runtime
language, parser and UI choices need native evidence; significant dependencies
need review, license/provenance and an ADR. Use the simplest suitable solution.
Project definitions, payloads, operator input and terminal output are untrusted.
Never interpolate them into shell commands. Privilege requires typed operations,
validated arguments and explicit authority. Debug mode cannot bypass safety.

Disk writes require explicit reviewed target confirmation. Distinguish planned,
performed and observed state; validate postconditions and report uncertainty.
Do not promise general destructive-install rollback. Preserve keyboard, serial,
low-color and plain-text flows; decoration cannot obscure prompts or inject
terminal controls. Keep secrets/private network details out of Git, default logs
and public evidence. Build hooks are reviewed code, not harmless configuration.

## Execution and evidence

Installer execution, builds, behavior tests and cross-build validation require
OpenBSD. For the owner-approved #95/#102 documentation adoption, use existing
supported-host content/lint/secrets, bundle/link, hook/signature/DCO checks and
separate review; no runtime suite is needed for unchanged executable source.
[PROJECT](PROJECT.md) records that scoped decision. For #96 use the
[first stock installer gate](docs/policy/verification.md#first-stock-installer-delivery).
Other behavior changes require OpenBSD and full `make verify`. Follow [development](docs/engineering/development.md)
for tools and target authority. No GitHub Actions, runners or hosted success publishers.

For behavior, define meaningful acceptance/failure checks first and prefer
red/green/refactor; reproduce bugs or record unavailable reproduction and alternate
evidence. Documentation uses source/link/policy/reader checks. A Test Design
Document is not proof of a red run. Preserve exact measured bytes and original
failures; update compatibility/evidence for changed behavior and never relabel
historical observations as fresh tests or native acceptance.

Continue routine fixes and bounded recovery on an already confirmed disposable
target within its accepted scope/resource limits. Stop dependent work on failure,
preserve evidence, diagnose and repair. Ask for major design decisions or expanded
effects; a new destructive target requires exact confirmation. No new fixture,
credential, disposal or native authority follows from adopting the method.

Apply the Codex routing profile selected in local project policy. When useful,
delegate bounded inspection to `temper_workflow`, accepted implementation to
`temper_implementer`, difficult analysis to `temper_analyst`, and separate final
review to `temper_reviewer`. Supply the work item/comments, policy, relevant
files, acceptance, checks and edit boundaries. Follow local escalation, fallback,
resource and execution limits; the lead owns integration and verifies evidence.

## Terra product role

Under the routing policy in PROJECT.md, assign accepted bounded product
documentation, visual inspection, explicitly authorized browser tasks and small
specified UI fixes to `temper_product`. Keep existing role assignments and all
local execution/risk/review limits. The lead may select the recorded Sol
implementer fallback explicitly; missing tools or authority remain blockers.

## Bounded delivery and discoveries

Follow the pinned [workflow](.agent-temper/docs/reference/workflow.md) and
[verification stopping rules](.agent-temper/docs/reference/verification.md#bound-attempts-and-stop)
with this project's selected local policies. Name the selected issues, bounded
outcome, exclusions, lead and integration acceptance in the owning work record.
Related issues may share one coherent delivery; new findings do not join it
automatically. Repair current acceptance, link genuine blockers and return
unrelated bugs or optimizations for milestone prioritization.

Respect the recorded local priority authority, WIP and execution limits; otherwise
use the workflow defaults. Recheck ownership and remaining acceptance on resumption.
Finish an accepted batch before pulling optional work. At an attempt limit or
repeated unexplained failure, preserve evidence and checkpoint/replan rather than
renewing the attempt or broadening scope. Required checks and action authority
remain binding. Preserve current branches/work and record any WIP transition;
no historical exception, new executor, role or permission is activated here.

Before substantial generated output, follow the
[artifact lifecycle](.agent-temper/docs/reference/artifact-lifecycle.md). Record the location, storage limit,
owner and retention trigger in the owning issue. Preserve required evidence,
active work and recovery assets under existing project authority.

## Product-independence standard

Follow [Suite-Standards5b5a36e](https://github.com/gonz0w/suite-standards/blob/5b5a36ea63989357c62eba132bec6f59c9e4f1e3/docs/standards.md#product-independence-and-bootweave-boundary).
Bootweave supplies generic contracts; each consumer owns its profiles/setup and
usage documentation. Existing local security, authorization and qualification
gates remain effective. This pointer grants no execution or new trust authority.
