# The package

## What is in it

OpenSSL's own build system (Perl `Configure`, `make`) decides which files make up
`libcrypto` and `libssl` and writes a few headers. The package keeps that result in
the archive:

- the C sources, as OpenSSL ships them (`crypto/`, `ssl/`, `providers/`, `include/`:
  headers, C and assembly files only);
- the headers and C files `Configure` and `make build_generated` write, generated once
  per release by this repository's workflow, not on the user's machine;
- the assembly files `Configure`'s perlasm scripts write, one tree per configuration
  under `asm/<configuration>/`;
- `include/openssl/configuration.h`, `include/crypto/dso_conf.h` and
  `include/crypto/bn_conf.h`: small dispatchers over the per-configuration files;
- `mcpp.toml`, which lists exactly the sources OpenSSL's build reads.

It is compiled by the consumer's toolchain. Nothing is prebuilt.

## Configurations

| Configuration (`Configure` target) | Targets | Assembly |
|---|---|---|
| `linux-x86_64` | Linux x86_64 | yes |
| `linux-aarch64` | Linux aarch64 | yes |
| `darwin-x86_64`, `darwin-arm64` (`darwin64-*-cc`) | macOS | yes |
| `windows` (`VC-WIN64A`) | Windows x86_64 | no (`no-asm`; the assembly needs NASM) |
| `generic64` (`linux-generic64`) | every other 64-bit target, e.g. riscv64 | no (`no-asm`) |

Every configuration is otherwise `no-shared no-dso no-engine no-apps no-tests`.
32-bit targets are not supported.

## Optimization

OpenSSL builds itself with `-O3`, and so does the package: the default feature
`optimized` adds it to the C sources whatever profile the program is built with.
`default-features = false` follows the program's profile instead. A dependency graph
in which any package asks for the default features keeps them.

## Default paths

`OPENSSLDIR` is `/usr/local/ssl` on unix and `C:/Program Files/Common Files/SSL` on
Windows. A program that wants the system's CA certificates must say where they are
(`SSL_CTX_set_default_verify_paths` finds nothing there), or set `SSL_CERT_FILE` /
`SSL_CERT_DIR`.
