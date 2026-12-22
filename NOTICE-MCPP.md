# mcpplibs/openssl 3.5.10

This archive is OpenSSL 3.5.10 (Apache-2.0, see LICENSE.txt) packaged as an mcpp
source library. It adds, and changes, only the following; `git diff openssl-3.5.10
mcpp/3.5.10` in https://github.com/mcpplibs/openssl shows all of it.

* `mcpp.toml` describes the build to mcpp.
* The headers and C files OpenSSL's own `Configure` and `make build_generated` write
  (`include/openssl/*.h`, `crypto/**`, `providers/**` generated sources), generated for
  the profiles named in `include/openssl/configuration.h`; the assembly files of each
  profile that has them are under `asm/<profile>/`.
* `include/openssl/configuration.h`, `include/crypto/dso_conf.h` and `include/crypto/bn_conf.h`
  are small dispatchers over the per-platform files Configure wrote.
* `crypto/o_str.c`: the `strerror_r` selection recognises musl (the POSIX signature).

Built with `no-shared no-dso no-engine no-apps no-tests`. OpenSSL's assembly is built
for x86_64 and aarch64 on Linux and macOS; Windows and other 64-bit targets are `no-asm`.
