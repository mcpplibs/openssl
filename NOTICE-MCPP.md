# mcpplibs/openssl 4.1.1

This archive is OpenSSL 4.1.1 (Apache-2.0, see LICENSE.txt) packaged as an mcpp
source library. It adds, and changes, only the following; `git diff openssl-4.1.1
mcpp/4.1.1` in https://github.com/mcpplibs/openssl shows all of it.

* `mcpp.toml` describes the build to mcpp.
* The headers and C files OpenSSL's own `Configure` and `make build_generated` write
  (`include/openssl/*.h`, `crypto/**`, `providers/**` generated sources), generated for
  the profiles named in `include/openssl/configuration.h`.
* `include/openssl/configuration.h`, `include/crypto/dso_conf.h` and `include/crypto/bn_conf.h`
  are small dispatchers over the per-platform files Configure wrote (Windows is LLP64:
  its `bn_conf.h` differs).
* `crypto/o_str.c`: the `strerror_r` selection recognises musl (the POSIX signature).

Built with `no-asm no-shared no-dso no-engine no-apps no-tests`.
