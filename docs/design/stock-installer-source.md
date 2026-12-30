# Generic stock installer/bootstrap source path

Owner: #5/#96, existing PR94 batch. The adopted production path uses the stock
OpenBSD installer and packages plus a small reviewed bootstrap. The 2026-10-23
product-independence correction supersedes the earlier suite-name dispatcher.
Bootweave is a third-party general-purpose installer, with no appliance repository
or runtime dependency. Consumer-specific profiles, scripts, roles, commissioning,
lineage and setup instructions belong in the consumer repository. Prior C/controller
research and historical evidence remain intact; no old result qualifies this path.

## Generic configuration and optional extension

`tools/stock_site.py:site_set` accepts exact immutable local package bytes, their
expected SHA256, explicit `openbsd` or `consumer` trust-domain labels, architecture
and an exact `root_package`. There is no product ID, name prefix or product allowlist.
The root must have consumer trust. `tools/package_closure.py` checks the reachable
acyclic supplied default-name dependency closure and measures archive/member bytes
without extraction or execution. Media arm64 maps to package directory aarch64;
accepted packing-list architecture retains its original value. The closure
reader measures native absolute `/etc/rc.d/<name>` entries only when each one
matches a literal `@rcscript` declaration and is an ordinary regular archive
member. Relative aliases and duplicate declarations refuse. Absolute paths
outside that narrow package format still refuse. This is metadata handling.
No archive member is extracted or run. Package predicates,
shared-library/script compatibility, signatures, installed allocation and supported
boards remain native qualification, not inferred from this metadata.

The optional `package-entry-v1` setup object has exactly four fields:

| Field | Validated source contract |
| --- | --- |
| package | Exact selected package filename with consumer trust. This declares which package supplies setup; ownership of the installed entry still needs native validation. |
| path | Canonical ASCII path below `/usr/local/libexec/`, at most192 bytes; no empty/dot/parent components, shell syntax or URLs. |
| sha256 | Exact lowercase64-hex executable digest, supplied from the reviewed built artifact. A digest is not publisher trust or execution authorization. |
| arguments | At most8 nonempty printable ASCII tokens, each at most128 bytes; shell-quoted individually, never evaluated as a command template. No secrets in this public configuration. |

Unknown/missing fields refuse. `setup=None` selects package-only installation.
An unrelated [archive-indexer example](../../examples/stock-site/archive-indexer.json)
demonstrates the same interface. Its inert digest is illustrative and cannot
qualify a real executable. A build owner calls `site_set(packages, expected,
authority, **configuration)` after independently admitting each artifact and the
extension's code/effects. Bootweave does not fetch an appliance repository or
import its Python/runtime. Consumers can use other installers and ordinary package
startup independently.

The assembler renders deterministic `site80.tgz` bytes in build-host memory,
containing exact packages, a closed report and `installer/stock/install.site`.
Before assembly, the selected package must declare the setup file under the
`/usr/local` prefix and supply an exact regular archive member with the
reviewed digest. The assembler hashes that member in the package stream.
Python is build-host tooling only. The bootstrap checks every package against
the digest embedded in the rendered script before running local-only pkg_add
with normal signature verification and a fixed cleared child environment. The
installed package database must resolve the exact selected package and list the literal installed
setup path as one of its members. The optional setup entry must also be a regular
non-symlink single-link root:wheel file, mode0500 or0555, with the admitted
executable digest before its one attempted invocation. The bootstrap keeps a
directory descriptor for the actual target root through package installation and
setup. Neither child inherits it. The bootstrap compares the held descriptor and
named root with the original identity before writes, before setup, and after
setup exits. It also rechecks the executable's package membership, metadata,
bytes and original device/inode pair after successful child exit.
The setup receives only the selected arguments in a fixed environment. No shell interpreter, environment
hook, eval, guessed role transition or suite-specific dispatch is supplied by
Bootweave. A reviewed consumer may implement its own setup in that package entry;
that executable and any interpreters/dependencies receive installation privileges
and require explicit review/authentication under the adopted extension policy.

The target owner must prevent concurrent path/parent/executable mutation and
independently establish actual containment, ownership and full executable closure.
The shell's checks do not eliminate check/use races or turn paths/hashes into
custody. Missing private inputs, role/lineage prerequisites or failed consumer setup
leave a partial installation, never product readiness. The consumer owns these
requirements and its boot/use/restart/protection acceptance. Bootweave reports
installation/setup observations separately. Fixed event codes suppress raw package
and setup diagnostics, with no shared secrets or implicit issuer/default policy.

### Pre-write stock supervisor

The scoped supervisor source targets BIOS OpenBSD 8.0 amd64 installer media
with exactly one writable disk, `wd0`. Before reading the reply, the supervisor
writes the [three-line confirmation](../configuration/stock-install.md#install-and-check-the-result)
to the terminal. Each line uses at most 40 printable ASCII columns. A failed
or short write stops the attempt before input or target access. Only
`install wd0` followed by a newline confirms. A blank line cancels.

After console confirmation and kernel inventory checks it runs stock MAKEDEV
in the ramdisk /dev for wd0 and cd1, then checks the inventory again. This
restores nodes removed by the stock unattended-upgrade probe. It holds the raw target before starting
the admitted ramdisk copy of the stock install script. The held raw node must match its name at
acquisition. Stock `MAKEDEV` can recreate that name while the original descriptor
is held. During setup the original descriptor must still identify the original
vnode and kernel device. A new node at the fixed name must be a protected
character device for the same kernel device on the same installer filesystem.
Before extracting sets, the supervisor holds the matching mounted FFS root.
During the post-install hook it can offer that same descriptor once on the original private setup channel. The
supervisor clears the stock async option on that held mount and rechecks the
mount before passing a descriptor. It keeps the session open through setup and
checks the held root when setup reports completion. The consumer sends one
completion byte only after its authorized writes, readback, sync and required
resource retirement succeed. The consumer stays on the original private
channel and waits for the supervisor to echo that byte before returning
success. The supervisor checks that the same stock installer child is still
running after the target recheck. It replies without blocking and requires
successful channel closure, original-child exit zero and target release
before reporting success. Missing or failed confirmation leaves the handoff
incomplete. Normal installed kernels refuse target acquisition.

This source needs an authenticated media entry and consumer handshake before
use. The bootstrap keeps descriptor 7 closed for preparation, package
installation, identity checks and logging. Only the reviewed setup may retain
the grant channel. The receiver must establish live supervisor identity and
compiler custody under its own contract before admitting writes. The supervisor
reply confirms its target and child checks for completion. The consumer owns
the write admission and durable state checks.
Copying a descriptor or replaying the request byte cannot create that trust.

### Read-only build-time media check

In a trusted OpenBSD 8.0 amd64 build guest, run the reviewed
`tools/stock-media-check.sh` from outside the transfer media. Pass the
absolute mount path of the read-only companion, the absolute path of the
independently admitted companion public key, and the approved SHA-256 digests
of that key and the signed companion manifest, in that order. Obtain those
digests through the operator's reviewed input record.

The checker uses the build system's OpenBSD release key and the official
`8.0/amd64/SHA256.sig` to verify the six stock sets in the scoped BIOS VM
profile. It checks `stock-supervisor` and `site80.tgz` using the separately
pinned key and `bootweave/SHA256.sig`. The reference ISO used during the lab
commissioning run lacks the official detached set manifest. Add the unmodified
release manifest when assembling a companion for this check. The checker
refuses when that manifest is absent. Its effects are limited to reading files
and reporting the verification result.

An optional fifth argument names a trusted staging parent. The checker creates
a fresh private tree beneath it and verifies the copied files before printing
the tree's path. The stock view at `8.0/amd64` contains exactly the six stock
sets and the official release manifest. The companion view at `bootweave`
contains the same signed site archive, supervisor and signed companion
manifest. Failed verification removes the staged tree. Run the four-argument
check on the projected tree to verify it again and detect any extra file in
the stock view.

### Ramdisk entry and prepared CD

Run `tools/stock-ramdisk.py` with the mounted input, admitted companion key,
key digest, manifest digest, original ramdisk `install.sub`, exact reviewed
native supervisor binary, exact reviewed generic site archive, and a private
absolute output parent. Use the **same** native build artifact that was signed.
The assembler calls the staging verifier, compares both signed companion
artifacts to the supplied build artifacts, and derives the seven file digests
from the verified copies. It checks the complete stock script before applying
the [8.0 amd64 delta](../../installer/ramdisk80.patch) and pins the result.
It also extracts the publisher's signed checksum list for the installed system.

The output contains two trees. Master `media/` as the read-only second CD.
In a private copy of the authenticated stock ramdisk, install the contents of
`ramdisk/bootweave/` as root with the staged modes and replace the stock
`/install -> install.sub` link with the staged `/install` link. The stock
console install choice now invokes the supervisor. The build owner must verify
the resulting ramdisk, ordinary stock device nodes for wd0 and cd1, boot path,
and immutable media attachments before use. Keep the build tools and trust
inputs outside the CDs. The overlay describes the interactive install choice
on the scoped offline machine. Other stock boot modes are outside this route.

After stock's initial unmount, the child requests media admission. The
supervisor mounts cd1c read-only, opens the six named stock files and the site
archive, checks their filesystem and pinned bytes, and retains the verified
descriptors. A second request replaces the stock set-source menu. The
supervisor holds the confirmed wd0a root, copies the three kernels and
extracts base, its embedded etc archive, comp and man into that directory.
It installs the publisher checksum list. The third request replaces stock's
post-install hook call. The supervisor extracts the signed site archive into
the held root, rechecks that root and forks the setup child. The child enters
the held directory with fchdir and chroot, retains it on descriptor 3 and
executes /install.site with a separate private socket on descriptor 7.
The stock child waits for the third reply throughout setup. The supervisor
sends that reply only after the consumer requests the target, reports
completion, receives its acknowledgement and the hook exits successfully.
A failed extraction
can leave a partial target and never authorizes a retry.

The source-size check charges every added ramdisk script line and the site
bootstrap. It measures both the retained entry and the complete separately
linked stock supervisor entry, including its media and target helpers, against
24 KiB each. The whole-source limit remains 256 KiB. Live generic installation
still requires newly admitted media and an exact confirmed target.

## Refusal, failure and acceptance

Commissioning requires a selected package entry, inherited root and channel,
and the installer kernel. Standalone invocation and package-only media refuse
before package installation. On the supervised path the hook compares its
chroot with the inherited root before creating its one-attempt marker.
Consumer package trust anchors, protected inputs, accounts and state
directories must be provisioned by the admitted consumer profile or package.
A failed setup or missing acknowledgement leaves a partial installation.
The build assembler writes only its private output. The legacy planner/CLI
retains its refusal. Authentic stock media/sets, separate native
package and consumer trust, exact freshly confirmed target, private input delivery,
original-child/resource retirement and real install/boot/use/restart evidence remain
mandatory. A one-attempt directory refuses repeats; it is not a crash-proof journal
or rollback. No automatic retry, disposal or reconstructed target authority exists.
The initial stock interpreter environment also requires native admission; clearing
child environments cannot retroactively establish it.

Proportional tests exercise deterministic assembly, exact inventory and package
closure, malformed extension refusal, literal argv, package-only operation and an
unrelated consumer. Interception replaces every effectful bootstrap function with
shell builtins, exercising actual stop-on-failure sequencing without package/root
operations; a standalone invocation checks refusal before effects. Shell syntax and ShellCheck cover
the template and rendered example. C/header plus runtime-shell source remains
charged to256KiB total and24KiB entry; component/runtime limits are unchanged.
For the first delivery, run `make verify-stock` on the OpenBSD candidate and
record the real install, setup, cold boot, smoke and restart results under the
[first stock installer gate](../policy/verification.md#first-stock-installer-delivery).

Central boundary: [Suite-Standards5b5a36e](https://github.com/gonz0w/suite-standards/blob/5b5a36ea63989357c62eba132bec6f59c9e4f1e3/docs/standards.md#product-independence-and-bootweave-boundary).
Stock references: [install.site](https://man.openbsd.org/OpenBSD-8.0/install.site.5),
[autoinstall](https://man.openbsd.org/OpenBSD-8.0/autoinstall.8),
[pkg_add](https://man.openbsd.org/OpenBSD-8.0/pkg_add.1).

For a fresh stock target, the site assembler accepts one optional
`consumer_key=(filename, public_bytes, expected_sha256)`. The media owner
must obtain the expected public-key digest independently and verify each
consumer package signature with that key before assembling the site. The
assembler places the pinned public file under `/etc/signify` for normal
native package verification and records its digest in the closure. The
consumer name cannot replace an OpenBSD key. Keep installation-specific
secrets outside the generic site and package archives.

## Opt-in launch relay experiment

Issue #145 authorizes a bounded research build. The normal supervisor still
expects G first. Only an explicitly built, independently measured and signed
relay supervisor may use the following preamble. A failed exchange cannot
select the normal path. No setup schema, environment or argument selects it.

On the original setup socket pair, before forking the hook, commit the SHA256
of a fresh 32-byte random tag on the exclusive installer terminal. Announce
the held target's device and inode on the same line. Send the raw tag on
the socket. The measured setup sends one 32-byte challenge before G.
Relay its lowercase hexadecimal encoding to the controller. Accept exactly
one 192-character lowercase hexadecimal line and LF on a canonical private
terminal. Decode the opaque 96 bytes and return them once on that socket.
No secret material belongs in these records. The controller and consumer
own proof issuance and verification. Neither console access nor a successful
relay proves authorization. Require an independently pinned consumer and
controller, original authenticated media and exclusive target ownership.

Keep stock blocked on S. Refuse unexpected rights, extra queued input,
lost children, target drift, short or invalid records and expired waits.
Use bounded relay waits inside the external VM deadline. Do not grant until
the consumer requests G. Existing grant, completion, hook identity, wait
and target release checks remain mandatory. Leave partial installations
out of service. The default driver retains its 24 KiB source limit. The
owner approved 28 KiB for the combined experimental driver, including
shared code, hook and delta. The whole-source limit remains 256 KiB.

Native tests use unrelated inert roles and a pseudo-terminal. Check the
commitment against the tag, challenge and response bytes, grant ordering
and successful exit. Exercise malformed console replies, child loss,
unexpected ancillary data, early grant requests, target drift and timeout.
Retain the existing default phase and failure matrix. No real installation
or consumer acceptance follows from these protocol tests.
