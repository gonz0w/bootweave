# Build and try the stock installer

The [reference installation](https://github.com/gonz0w/bootweave/pull/94#issuecomment-7264603727)
used an offline OpenBSD 8.0 amd64 BIOS VM, one blank 16 GiB IDE disk (`wd0`)
and read-only optical media. Use the stock keyboard console or a serial terminal.
The consumer supplies signed packages, a reviewed setup executable, private
installation inputs and a local smoke check. Review the
[results and limits](../compatibility/matrix.md#stock-installer) before starting.
Installation overwrites the confirmed disk. Use a disposable target.

## Build the two installation inputs

1. Start in the signed Bootweave checkout in a disposable OpenBSD 8.0 amd64
   development guest with the [development tools](../engineering/development.md).
   Run `make verify-stock` as the test user. A successful run leaves the native
   supervisor in `bin/stock-supervisor`. Keep that exact binary for signing
   and ramdisk assembly.
2. Authenticate the stock installer ISO and the six stock files against the
   OpenBSD release signature. Obtain the complete local package dependency
   closure and verify each package with its intended publisher key. Use the
   [archive indexer build example](author-guide.md#build-the-archive-indexer-site)
   or call `tools.stock_site.site_set` from your reviewed build code. Supply
   the package bytes, independent digests, trust domains, root package, setup
   entry and independently pinned consumer public key. Keep the resulting
   `site80.tgz` as `$site_archive` for the next step.
   Supervised commissioning requires a setup entry that implements the target
   grant and completion exchange. The [site contract](../design/stock-installer-source.md)
   describes the inputs, including the example's placeholder digest.
3. Sign the companion checksum manifest covering `stock-supervisor` and
   `site80.tgz` with the authorized companion key. Obtain the expected public
   key and signed-manifest digests independently. In the OpenBSD build guest,
   decompress a private copy of the verified release `bsd.rd` to `kernel`,
   then use `rdsetroot -x kernel ramdisk.fs` to extract its filesystem.
   Mount only that scratch filesystem and locate its original `install.sub`. In the
   input media tree, put the six sets and official `SHA256.sig` under
   `8.0/amd64/`, and the supervisor, site archive and companion `SHA256.sig`
   under `bootweave/`. Run the
   following from the checkout with absolute paths to the reviewed inputs and
   an existing private output parent.

   ```sh
   python3.14 -B tools/stock-ramdisk.py "$media" "$companion_key" \
       "$key_sha256" "$signed_manifest_sha256" "$stock_install_sub" \
       "$native_supervisor" "$site_archive" "$output_parent"
   ```

   On success the command prints a new directory. Its `ramdisk/` contains the
   install entry and pinned inputs, and `media/` contains the verified sets and
   signed companion files. The [ramdisk assembly instructions](../design/stock-installer-source.md#ramdisk-entry-and-prepared-cd)
   describe where to install the overlay in the private ramdisk copy.
4. Install the overlay in the mounted scratch filesystem as root, preserving
   its modes and the `/install` link. Verify the installed bytes and the
   `rwd0c`, `wd0a` and `cd1c` device nodes against the build profile.
   Sync, unmount and detach the scratch filesystem. With `kernel` and
   `ramdisk.fs` in your private build directory, re-embed it and verify that
   the compressed boot image contains the resulting kernel.

   ```sh
   rdsetroot kernel ramdisk.fs
   rdsetroot -x kernel readback.fs && cmp ramdisk.fs readback.fs
   gzip -9cn kernel > boot.rd
   gzip -dc < boot.rd | cmp - kernel
   ```

5. To master a combined BIOS ISO, start with a private copy of the verified
   `media/` tree. Install `boot.rd` there as `bootweave/bsd.rd`. Keep the
   original publisher-signed `8.0/amd64/bsd.rd` in the set tree. Copy `cdboot`
   and `cdbr` from the authenticated 8.0 amd64 release into `cdboot` and
   `bootweave/cdbr`, respectively. Set `etc/boot.conf` to select
   `set image /bootweave/bsd.rd`. For the serial console, put `set tty com0`
   on the preceding line. The reference build used the following mastering
   command with a fresh ISO output path outside the tree.

   ```sh
   xorriso -as mkisofs -iso-level 2 -R -V BW96_OPENBSD80 \
       -b bootweave/cdbr -c bootweave/boot.catalog -no-emul-boot \
       -boot-load-size 4 -o "$new_iso" "$media_tree"
   ```

   Read back the boot entry, patched installer, supervisor, media pins and
   signed files from the finished image. Attach the combined ISO twice,
   read-only, as boot CD `cd0` and set source `cd1`.

## Install and check the result

1. With the VM stopped, record the blank image's exact host identity, size,
   digest and lack of backing storage. Review the media digests and VM disk
   attachments. Confirm this specific image may be partitioned, formatted and
   overwritten. Keep every other writable disk and the network detached.
2. Boot the installer CD and choose the stock interactive install option.
   Bootweave displays this prompt before it opens the target.

   ```text
   Installing will overwrite disk wd0.
   Press Enter on a blank line to cancel.
   To continue, type install wd0
   ```

   Match the approved host image to the sole guest disk. If any line is missing
   or the target is uncertain, do not confirm. Press Enter on an empty line
   to cancel. To proceed, type `install wd0` exactly and press Enter.
   At the stock disk prompts check the root disk and the approved partition
   layout before accepting the write. A changed target or different media
   needs fresh review and confirmation.
3. Let the supervisor finish. Record stock set installation and kernel relinking,
   native package installation, and consumer setup completion separately. A
   supervisor exit of 78 reports an incomplete attempt. Follow the recovery
   procedure below if setup fails or its completion reply is missing.
4. After successful installation, sync and halt, detach both optical drives,
   then cold-boot the same disk. Exercise a consumer function with a known
   input and compare its result with an independently known expected output.
   Record a non-secret observation of the commissioned configuration as well.
5. Allow background kernel relinking to finish before requesting a restart.
   In the running kernel's directory under `/usr/share/relink/kernel/`, check
   that `relink.log` was written since this boot and contains
   `Kernel has been relinked and is active on next reboot.` Check the resulting
   kernel with `sha256 -C /var/db/kernel.SHA256 /bsd`. On failure, retain the
   current log before another boot replaces it. Restart from the same disk,
   repeat the consumer check, compare the configuration observation, and wait
   for the new boot's relink and checksum checks before the final halt.

## Recover from a partial install

Record the last successful stage and the supervisor result. For example, an
earlier reference install authenticated and added the consumer package, then
setup refused because protected site inputs had the build user's UID and GID.
The package and stock files were already present on the target. The required
ownership for those inputs was root:wheel. [Observed failure](https://github.com/gonz0w/bootweave/issues/96#approved-reference-install-reached-setup-and-refused-archive-ownership)

Sync and halt the guest when possible. Retain the stopped partial disk and the
media identities. If shutdown or completion was uncertain, record that explicitly.
Leave the one-attempt marker in place. Inspect archive ownership, modes, package
bytes and setup identity against the consumer's requirements off the target.
Correct the build input, sign the changed manifest, verify the rebuilt media and
obtain confirmation for a fresh blank disk before another install. Keep raw
console output and private setup data out of public reports.
