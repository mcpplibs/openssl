# mcpplibs/openssl

OpenSSL as an mcpp-native source package. This repository is a fork of
[openssl/openssl](https://github.com/openssl/openssl). The default branch (`main`)
holds the tooling, the workflows and this document; each release line lives on a
branch `mcpp/<upstream version>` that is an upstream tag plus a small, reviewable
increment, and every release is published as
`openssl-<upstream version>-mcpp<N>.tar.gz`.

```
git diff openssl-3.5.10 mcpp/3.5.10      # everything this repository adds to upstream
```

| What | Where |
|---|---|
| Package identity in the mcpp index | `compat.openssl` ([mcpp-index](https://github.com/mcpplibs/mcpp-index)) |
| Release branch | `mcpp/<upstream version>` (an upstream tag, one commit on top) |
| Release tag | `v<upstream version>-mcpp<N>` (never moved; a re-release is N+1) |
| Release archive | `openssl-<upstream version>-mcpp<N>.tar.gz` (also on the GitCode mirror `mcpp-res/openssl`) |
| Versions | 3.5.x (the LTS line, the default) and 4.1.x (opt in) |

## What the package is

OpenSSL's own build system (Perl `Configure`, `make`) decides which C files make up
`libcrypto` and `libssl` and writes a few headers. The package keeps that result in
the archive, so building it needs only a C compiler and mcpp:

* the C sources, as OpenSSL ships them (the archive carries `crypto/`, `ssl/`,
  `providers/` and `include/`, headers and `.c`/`.inc` files only);
* the headers and C files `Configure` and `make build_generated` write, generated once
  per release by the workflow in this repository (not on the user's machine);
* `mcpp.toml`, which lists exactly the sources OpenSSL's build reads;
* `include/openssl/configuration.h` and `include/crypto/dso_conf.h` are small dispatchers
  over the three per-platform files `Configure` wrote (unix, darwin, Windows). Only 64-bit
  targets are covered.

It is compiled by the consumer's toolchain: glibc, musl, macOS and Windows, x86_64 and
aarch64, from one source set. Nothing is prebuilt.

**Configuration:** `no-shared no-dso no-engine no-asm no-apps no-tests`. `no-asm` is
a deliberate first-phase choice, not a hidden one: it is several times slower for
AES-GCM, SHA-2 and ChaCha20-Poly1305 than OpenSSL's assembly (on one AVX2/AES-NI machine
AES-256-GCM ran at 207 MB/s against 8,780 MB/s). An assembly feature is the planned
follow-up.

**Defaults the package cannot know:** `OPENSSLDIR` is `/usr/local/ssl` on unix and
`C:/Program Files/Common Files/SSL` on Windows, so a program that wants the system's CA
certificates must say where they are (`SSL_CTX_set_default_verify_paths` finds nothing
there), or use `SSL_CERT_FILE` / `SSL_CERT_DIR`.

**Test coverage:** this repository builds the archive and runs known-answer tests
(SHA-256, HMAC-SHA-256, AES-GCM) plus a TLS 1.3 handshake and record round trip, on
Linux (glibc, musl static, LLVM; aarch64 musl builds), macOS and Windows. It does not run
OpenSSL's own test suite.

## Rules the tooling keeps

| | Rule | Checked by |
|---|---|---|
| I1 | No upstream file changes, apart from `crypto/o_str.c` (musl's `strerror_r`); upstream's `.github/` is removed from the branch | `mcppossl.py branch` |
| I3 | `mcpp.toml` lists the sources OpenSSL's build reads for each platform, and every listed file exists | `assemble`, `check` |
| I4 | The manifest version is the upstream version (`opensslv.h`) | `check` |
| I5 | The archive is deterministic: the uncompressed tar's sha256 is recorded and reproducible | `pack` |
| I9 | Every upstream file in the archive equals the one in the official tarball, whose sha256 is checked against upstream's `.sha256` | `fetch`, `check` |
| I10 | The files generated on Windows equal the ones generated on unix, except the dispatched headers | `assemble` |

Not yet done: verifying the upstream tarball's PGP signature (only the `.sha256` published
beside it is checked).

## Layout of this branch

```
mcpp/tools/mcppossl.py    fetch / configure / assemble / overlay / pack / check / branch
mcpp/tools/prepare.pl     reads configdata.pm: the source closure, the defines, the system libraries
mcpp/tests/consumer/      the program that is built against the archive
.github/workflows/build.yml
```

## Release procedure

1. Run the **Build** workflow for the upstream version (`workflow_dispatch`, input
   `versions`). It generates on unix, darwin (cross-configured on Linux) and Windows,
   assembles, and tests the archive in six configurations. Download the artifacts
   `overlay-<version>` and `asset-<version>` of a green run.
2. In a clone that has the upstream tag, `python -I mcpp/tools/mcppossl.py branch
   --version <v> --repo <clone> --overlay <overlay dir> --worktree <dir>` commits the
   overlay on the upstream tag as `mcpp/<v>` (it refuses anything I1 does not allow).
3. `python -I mcpp/tools/mcppossl.py pack --tree <worktree> --out <archive>` and compare
   the printed uncompressed-tar sha256 with the artifact's `tar.sha256`: equal means the
   branch is exactly what the workflow tested.
4. Push the branch, tag `v<v>-mcpp<N>`, create the release with the archive and its
   `.sha256`, mirror it to GitCode, and register it in the index.

## License

OpenSSL 3.x and later is Apache-2.0 (`LICENSE`). The tooling here is Apache-2.0 as well.
