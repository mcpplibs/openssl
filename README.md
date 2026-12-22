# mcpplibs/openssl

[![Upstream: openssl/openssl](https://img.shields.io/badge/upstream-openssl%2Fopenssl-721412?style=for-the-badge&logo=openssl&logoColor=white)](https://github.com/openssl/openssl)

OpenSSL packaged as a source library for [mcpp](https://github.com/mcpp-community/mcpp).
The sources are upstream's releases; building them needs a C compiler and mcpp, not Perl
or `make`.

## Use it

```toml
[dependencies.compat]
openssl = "3.5.10"
```

```cpp
#include <openssl/ssl.h>
```

The package is `compat.openssl` in [mcpp-index](https://github.com/mcpplibs/mcpp-index).

## Versions

| Version (branch) | Line | Upstream release | Download | Notes |
|---|---|---|---|---|
| [**3.5.10**](https://github.com/mcpplibs/openssl/tree/mcpp/3.5.10) | 3.5 LTS | 2026-12-01 | [v3.5.10-mcpp2](https://github.com/mcpplibs/openssl/releases/tag/v3.5.10-mcpp2) | Recommended |
| [3.5.9](https://github.com/mcpplibs/openssl/tree/mcpp/3.5.9) | 3.5 LTS | 2026-09-29 | [v3.5.9-mcpp1](https://github.com/mcpplibs/openssl/releases/tag/v3.5.9-mcpp1) | The version most index packages pin |
| [3.5.1](https://github.com/mcpplibs/openssl/tree/mcpp/3.5.1) | 3.5 LTS | 2025-07-01 | [v3.5.1-mcpp1](https://github.com/mcpplibs/openssl/releases/tag/v3.5.1-mcpp1) | For projects that pin it |
| [4.1.1](https://github.com/mcpplibs/openssl/tree/mcpp/4.1.1) | 4.1 | 2026-12-01 | [v4.1.1-mcpp2](https://github.com/mcpplibs/openssl/releases/tag/v4.1.1-mcpp2) | Opt in: OpenSSL 4 changes the API |

## Features

| | |
|---|---|
| Platforms | Linux (glibc, musl), macOS, Windows; 64-bit |
| Assembly | x86_64 and aarch64 on Linux and macOS |
| Speed | Checked in CI against OpenSSL's own build: same symbols, at least 90% of its speed |
| `optimized` (default) | `-O3` whatever profile your program is built with |
| Licence | Apache-2.0 ([LICENSE](LICENSE)) |

To build the library with your program's own flags instead:

```toml
[dependencies.compat]
openssl = { version = "3.5.10", default-features = false }
```

## Documentation

| Document | What it covers |
|---|---|
| [The package](docs/package.md) | Contents, configurations, optimization, default paths, limits |
| [Development](docs/development.md) | Repository layout, tooling rules, tests |
| [Releasing](docs/releasing.md) | How a release branch, tag and archive are made |

## Branches

- `main`: the tooling, the CI workflow and these documents. No OpenSSL source.
- `mcpp/<version>`: the upstream tag plus what the package adds.
  `git diff openssl-3.5.10 mcpp/3.5.10` shows all of it.
