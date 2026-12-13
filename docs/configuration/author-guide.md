# Installer author guide

## Package a project for the stock installer

Start with the [OpenBSD 8.0 stock guide](stock-install.md). Your build supplies
authenticated package bytes, independent digests, trust domains, a root package
and the pinned public key for consumer packages. For supervised commissioning,
include the reviewed setup entry from that package. See the
[site assembly contract](../design/stock-installer-source.md) for the exact
inputs to `tools.stock_site.site_set`.

### Build the archive indexer site

Run the [example](../../examples/stock-site/build.py) from the checkout root
as an unprivileged user in the OpenBSD 8.0 amd64 development environment.
The [reviewed template](../../examples/stock-site/archive-indexer.json) fixes
the root package, setup path and arguments. The command replaces its placeholder
setup digest in memory. To adapt the example, review those fields and the
setup executable in your consumer's own build code.

Supply your own authenticated packages. This example assumes a consumer package
named `archive-indexer-1.0.tgz` with a single OpenBSD dependency,
`libsample-1.0.tgz`. The names are illustrative. Bootweave does not ship
these packages. Use `--consumer` or `--openbsd` once per package according
to its publisher. Omit `--openbsd` if the package has no such dependencies.
The setup executable must implement the [target grant and completion exchange](../design/stock-installer-source.md#pre-write-stock-supervisor).

Set `inputs` to the absolute path of a protected directory containing the
verified packages and the consumer's public package key. Use regular files
and keep the inputs and directories unchanged during assembly. Supply four
lowercase SHA-256 values from independent trusted records for the two exact
package archives, the public key file and the reviewed setup executable.
Do not derive the expected values from the files being checked. Keep private
keys and secrets out of this command.

Set `out` to a fresh absolute directory name under a private parent outside
the checkout. Allow memory for the packages and generated archive, and space
for the archive on a filesystem that supports hard links. Check the build
[storage budget](../engineering/storage-retention.md) before assembly.

```sh
mkdir -m 700 "$out" &&
python3.14 -IB examples/stock-site/build.py \
    --consumer "$inputs/archive-indexer-1.0.tgz" "$indexer_sha256" \
    --openbsd "$inputs/libsample-1.0.tgz" "$libsample_sha256" \
    --key "$inputs/indexer-pkg.pub" "$public_key_sha256" \
    --setup-sha256 "$setup_sha256" "$out"
```

On success the command prints the package count, archive size and SHA-256.
Set `site_archive="$out/site80.tgz"` and compare `sha256 -q "$site_archive"`
with that result. Keep the exact bytes for the companion manifest in
[step 3 of the stock build](stock-install.md#build-the-two-installation-inputs).
The companion signature, native package authentication and installed setup
checks remain necessary. Check application behavior and state after cold
boot and restart.

On refusal, stop before signing. Check the package names, required dependencies,
publisher assignments, setup declaration and all pins. The command stages the
complete archive privately and cannot replace an existing `site80.tgz`.
If interrupted or publication fails, preserve the directory for inspection.
A staging file or even a complete linked archive may remain. Correct the cause
and use a new directory. Never assume a leftover file is the approved output.

To exercise this example without real packages, run
`make check-stock-metadata` for synthetic in-memory assembly or `make test-stock`
on the authorized OpenBSD development target for the command and file checks.
Neither test signs or installs the example.

## Read-only metadata quick start

The earlier planner accepts OpenBSD 7.9 metadata. Its output cannot drive
the 8.0 installation. See the [native results and limits](../testing/project-plan-native-progress.md)
for the tested amd64 BIOS profile.

From the repository root in an [authorized OpenBSD environment](../engineering/development.md),
build with `make build`. Save the example below as `project.json`, then run as
an unprivileged user.

```sh
bin/bootweave plan < project.json
```

An example `project.json` definition is:

```json
{
  "schema_version": 1,
  "project": {"id": "offline-viewer", "name": "Offline Viewer"},
  "system": {"release": "7.9", "architecture": "amd64"},
  "payload": {
    "file": "viewer.tar",
    "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }
}
```

The digest above is a synthetic claim. The planner neither opens the named payload
nor measures/authenticates it. Every successful plan says the target is unselected
and authorized, performed and independently observed operations are all absent.
The output is a human advisory, not an installation request or machine interface.

All fields are required. Unknown or duplicate members reject. Keys must use the
literal spelling above. Values are bounded printable ASCII; names must contain a
non-space character. IDs start with lowercase a–z and contain only lowercase
letters, digits and hyphens (64 bytes maximum). Names allow 80 bytes. Payload
basenames start with an ASCII letter/digit and contain only letters, digits, dot,
underscore and hyphen (128 bytes maximum). Digests have exactly 64 lowercase hex
characters. Only the requested release `7.9` and architecture `amd64` are accepted;
that metadata acceptance does not claim an installation support profile.
See the [complete version-1 contract](../design/project-plan.md) for escape rules,
limits and exits. Version 1 is frozen; changed meanings require a reviewed version.

Supply a regular file of at most 16384 bytes through a read-only descriptor at
offset zero. Piped/terminal/device/read-write input and input/output file aliases
refuse. Do not put the definition or its pathname in command arguments. Do not put
credentials or private operator data in public display metadata. Failures emit
fixed diagnostics without echoing rejected content. A failed output can leave a
partial display; only exit zero establishes complete output, never authority.

The planner changes no terminal attributes, uses no color, and emits full labeled
fields for keyboard, serial and plain displays. Narrow displays can wrap lines.
It creates no files/processes/sockets and opens no paths; caller-selected output
descriptors and filesystem read access times remain outside that statement.

## Prepare a project definition

Describe your application, support owner, license and source provenance. Select
an exact proposed OpenBSD release/architecture and hardware boot profile. Identify
verified OS sets, application packages, configuration files and firmware needs.
List minimum disk/memory/network requirements and distribution rights.

Describe branding and original artwork with terminal-safe fallbacks. Write the
operator's steps: required/optional inputs, conditions, defaults, help text,
validation, secrets and the final change summary. Include an unrelated generic
service example when evaluating the engine's extension contract.

Specify accounts, service enablement and bindings, management access, TLS trust,
SSH policy and required readiness checks. Disabled services and restricted
management are the default direction; an application-specific exception needs a
reason and tests. Do not assume installing a generic webserver configures your
application's administration endpoint.

Document what the installer configures once and what the product owns thereafter.
For optional peer setup, specify the owning product's existing pairing contract,
credential lifecycle, connectivity checks and pending/unreachable behavior. Do not
introduce product replication semantics in the common engine.

## Qualification and distribution

Use disposable disks and isolated networks. Test standalone/offline paths, invalid
input, interrupted installation, wrong disk identity, payload tampering, lost
network access, secret handling and readiness failure. Keep private inventories
out of reports. Follow [native acceptance](../testing/native-gate.md).

Before distribution, document exact build inputs, licenses, signature verification,
known limits, supported profiles, recovery procedure and how to request help.
The intended future quick start must include a fully working generic profile,
reference documentation, migration rules and troubleshooting after its design is
accepted. Do not copy speculative configuration snippets into production tooling.

The [project trust design](../design/project-trust/PRD.md) describes broader
requirements and privilege boundaries. The planner's JSON syntax and the
stock build API serve different purposes. Neither defines a general-purpose
installation profile language.
