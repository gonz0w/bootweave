# Bootweave

Bootweave helps independent projects install OpenBSD and authenticated local
packages from offline media. The stock installer handles the operating system.
A small bootstrap invokes the project's reviewed setup from the installed system.
Bootweave is an independent BSD-3-Clause project with no OpenBSD endorsement.

**Tested on one OpenBSD 8.0 amd64 BIOS VM.** The [reference installation](https://github.com/gonz0w/bootweave/pull/94#issuecomment-7264603727)
completed package setup. The installed compiler produced the expected result
after a cold boot without media and again after restart. Configuration persisted
and [kernel relinking passed on both boots](https://github.com/gonz0w/bootweave/pull/94#issuecomment-7265133204).
There is no published release or supported installer image yet.

## Start here

- **Package authors** — [Prepare your project](docs/configuration/author-guide.md) and review the [package and setup contract](docs/design/stock-installer-source.md). Your project owns its services, configuration, private inputs and functional checks.
- **Operators** — [Build the media, confirm the target and recover from a partial install](docs/configuration/stock-install.md). The tested path uses one blank 16 GiB disk. Installation overwrites it.
- **Contributors** — Check [compatibility and evidence](docs/compatibility/matrix.md), the [release milestones](https://github.com/gonz0w/bootweave/milestones) and [development prerequisites](docs/engineering/development.md).

## Project references

- [Engineering policy and setup decisions](PROJECT.md), [Agent Temper method](.agent-temper/METHOD.md) and [source revision](.agent-temper/SOURCE.md)
- [Work selection](docs/engineering/backlog.md) and [documentation guide](docs/process/document-lifecycle.md)
- [Accepted scope](docs/adr/0001-generic-public-foundation.md)
- [Product requirements](docs/product/PRD.md) and [architecture](docs/architecture/baseline.md)
- [Consumer-owned configuration](docs/configuration/appliance-product-requirements.md)
- [Security boundaries](docs/security/threat-model.md), [debugging](docs/debugging.md) and [security reporting](SECURITY.md)
- [Native acceptance gate](docs/testing/native-gate.md) and [contribution and local review](CONTRIBUTING.md)

<details>
<summary>Earlier designs and internal research</summary>

- [Appliance design](docs/design/production-appliance.md) and [8.0 metadata](docs/design/openbsd80-baseline.md)
- [Read-only project planner](docs/design/project-plan.md) and [staged trust adoption](docs/design/project-trust/ADOPTION.md)
- [Internal fixed signature stage](docs/design/signature-verifier.md) and [portable evidence](docs/testing/signature-verifier-host.md) (no CLI or native qualification)
- [Internal compiled-policy/digest binding](docs/design/policy-binding.md) and [portable evidence](docs/testing/policy-binding-host.md) (no signature verdict or CLI authority)
- [Internal content-review model and plain-text renderer](docs/design/content-review.md) and [portable evidence](docs/testing/content-review-host.md) (signature authentication unestablished; no CLI or operation authority)
- [Internal fused authenticated-review contract](docs/design/authenticated-composition.md) and [portable evidence](docs/testing/authenticated-composition-host.md) (real internal pipeline with inert verifier double; no CLI, native qualification or operation authority)
- [Trusted entry/output design and internal process guard](docs/design/trusted-entry-output.md), [guard evidence](docs/testing/trusted-start-host.md) and [closed fixed-output evidence](docs/testing/authenticated-output-host.md); [reservation-bound capture](docs/testing/reserved-capture-host.md) and [closed startup lifetime](docs/testing/start-lifetime-host.md) preserve one pre-timer origin, permanent cancellation flag and failure uncertainty. [Closed entry ownership](docs/testing/entry-ownership-host.md) composes sole input/material/final-boundary responsibility (unlinked; the normal entry boundary refuses, and CLI/confinement/native qualification remain gated).
- [Source-only native boundary and review dispatcher](docs/design/native-entry-source.md) and [portable evidence](docs/testing/native-entry-host.md); production retains its legacy planner and unconditional entry refusal. Locked native handoff and CLI activation remain qualification gates.
- [Research and decisions](docs/research/openbsd-installers.md)
- [First native profile proposal](docs/design/native-profile/PRD.md)

</details>

## Develop locally

Agent Temper defines the general development method. The OpenBSD target and
check-environment rules below are Bootweave's own choices, not framework defaults.

Developer output follows the [bounded storage policy](docs/engineering/storage-retention.md).

Read [development prerequisites](docs/engineering/development.md) before running
commands. Installer execution, builds, behavior tests and cross-build checks
require an authorized OpenBSD environment. Source inspection and editing can use
other hosts. For the documentation-only method adoption, PROJECT records the
owner-approved supported-host content/lint/secrets, provenance/link, hook and
signature/DCO checks. Older host-test evidence remains historical.

On an authorized OpenBSD 8.0 development target, `make tools` checks the
admitted system tools and Python dependencies. The Mac/Linux bootstrap supplies
the existing portable checks. Run `make verify-stock` for the first installer's
native build, stock tests and source checks. Full `make verify` also requires the genuine
authentication inputs and authority described in the development prerequisites.
Results apply to the exact source and environment that ran.

Checks run locally in the foreground. GitHub Actions and hosted/self-hosted runners
are not used. Signed Conventional Commits, author DCO and reviewed PRs are required.
Python and check tools are development-only; no Python installed-system dependency
is selected. See [PROJECT](PROJECT.md) for persistent local decisions and
[review](docs/engineering/review.md) for integration gates.

## Historical research and qualification

The results below apply only to their recorded source, environment and authority.
Commands in historical documents do not authorize a new run or restore Mac/Linux
behavior validation. New executions follow the current development prerequisites.

The [plain-text research simulation](research/ui/README.md) has host and
[OpenBSD 7.9 native evidence](docs/research/plain-ui-native-evidence.md). It remains
a research simulation; no runtime adoption or installer implementation follows.
The [native ramdisk experiment](research/ramdisk/README.md) packages it in private,
diskless BIOS media and records [build/console evidence](docs/research/ramdisk-ui-native-evidence.md).
The [read-only storage probe](research/storage/README.md) has a native static build
and fresh native diskless, 8 GiB and undersized-disk evidence under the accepted
read-only virtio research amendment.
The [confirmed-handoff prototype](research/handoff/README.md) now has host PTY checks.
Its first native build preparation [stopped before set extraction](docs/research/installer-handoff-stopped-evidence.md).
The accepted corrected run has [native evidence](docs/research/installer-handoff-native-evidence.md):
19 PTY checks, 19 serial/VGA rejections, two verified stock installs and offline OS
boots, a separate partial-install case and full disposal. Stock background kernel
relinking was interrupted during VGA shutdown; a subsequent kernel boot remains
unqualified. This is bounded research, with no production installer adoption.
The [read-only payload inspector](research/payload/README.md) checks a bounded
synthetic ustar subset with twelve host regression groups and
[bounded native evidence](docs/research/payload-native-evidence.md): dynamic/static
builds and 90 checks each on serial and keyboard/VGA. Distinct on-wire directory
alias coverage, authentication, extraction and broader qualification remain separate
gates.
The [host-only authentication controller](docs/research/payload-authentication-host-evidence.md)
adds eight synthetic signature/identity/failure groups and inspects the same retained
bytes after verification. It uses the existing reviewed local verifier; native
authentication, production trust policy and extraction remain unqualified.
The [native authentication experiment](docs/research/payload-authentication-native-plan.md)
has [native evidence](docs/research/payload-authentication-native-evidence.md):
original C/base-signify dynamic/static builds, 128 authentication/alias checks and
90 historical checks on each console, key cleanup and complete fixture disposal.
Production trust policy, extraction and runtime adoption remain unqualified.

The [accepted placement scope](docs/research/payload-placement-spike.md) authorizes
bounded authenticated file creation in fresh owned guest roots. Original C planning,
a restricted unprivileged writer and independent postcondition/failure checks have
[410 serial checks in an earlier stopped run](docs/research/payload-placement-native-evidence.md).
The [accepted fresh rerun](docs/research/payload-placement-rerun-plan.md) now has
[820 serial and keyboard/VGA checks](docs/research/payload-placement-rerun-evidence.md),
observed native key cleanup, clean halts and full fixture disposal. A test observer
correction waits for measured child execution before signaling; resource and
confinement checks remain enforced. No production installer/runtime interface is adopted.

The [authenticated review and placement composition](docs/research/payload-authorization-flow.md)
now connects full file-effect review and fresh confirmation to that confined writer.
[Native evidence](docs/research/payload-authorization-native-evidence.md) records
976 required serial and keyboard/VGA checks, honest partial-state reporting, native
key cleanup, clean halts and full disposal. Earlier unqualified attempts are recorded;
production installer integration and runtime adoption remain separate decisions.

The [complete installed-target payload slice](docs/research/installed-payload-flow.md)
now has [1068 required native checks and observed exact teardown](docs/research/installed-payload-native-progress.md#completed-independent-readback-and-exact-disposal-2026-10-15):
976 build regressions and 46 installed cases each on serial and keyboard/VGA.
Confirmed offline stock installation, installed-root authorization, full actual
review/fresh confirmation, refusal/partial-state cases, retained placement and
independent later readback passed under the accepted OpenBSD 7.9 amd64 BIOS/TCG
research fixture. Native terminal/resource checks, clean halts, complete target/media
hashes and absence of handles/mounts passed. Earlier stopped attempts remain recorded.

The three exact disposable disks, owned media/staging/credentials/raw captures and
helpers were logically disposed; sanitized evidence and reused global tools remain.
Exact-target authority has ended. Production installer integration, runtime adoption,
generic project/service readiness and broader hardware/profile acceptance remain
separate decisions.

The [first project planner](docs/design/project-plan.md) implements a read-only
`bootweave plan` entry point in original base C with strict version-1 JSON metadata.
Its [runtime/contract decision](docs/adr/0003-read-only-project-planner.md) is accepted
for this bounded feature. The focused command is `make build test-plan` on an
authorized OpenBSD check host. Historical host builds provided help/version and
refused planning outside OpenBSD. See the
[author guide](docs/configuration/author-guide.md) and
[host evidence](docs/testing/project-plan-host.md). Exact native fixture approval was
received; [stock installation and full-kernel prerequisites passed](docs/testing/project-plan-native-progress.md).
The CPU-timer correction and accepted test-only trace method now have **5,882
required native checks**, complete serial/keyboard-VGA plans, independent retained
readback and observed exact guest cleanup. Production resource limits are unchanged;
traces use source-correlated companions under the [accepted evidence amendment](docs/testing/project-plan-trace-amendment.md).
Following explicit approval, [exact host disposal and independent absence](docs/testing/project-plan-native-progress.md#final-approved-host-disposal-and-authority-ended)
completed and that target authority ended. Full results, original failures and
prior approval rejections remain recorded. The [native run plan](docs/testing/project-plan-native-plan.md),
implementation, corrections and final evidence remain together in PR #75. This
bounded planner result does not qualify a production installer or broader profile.

The earlier [profile and effect-plan coordinator](docs/design/installer-source.md)
remains separate from the stock installer. Its refusal of production writes
still applies to that research path.
