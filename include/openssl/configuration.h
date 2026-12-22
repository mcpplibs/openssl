/*
 * mcpplibs/openssl: platform dispatch for OpenSSL's generated configuration.
 *
 * OpenSSL's Configure writes one configuration.h per platform. The files below
 * are Configure's output, unchanged, for linux-x86_64 (linux-x86_64), linux-aarch64 (linux-aarch64), generic64 (linux-generic64), darwin-x86_64 (darwin64-x86_64-cc), darwin-arm64 (darwin64-arm64-cc), windows (VC-WIN64A).
 * Only 64-bit targets are covered: the unix files assume an LP64 model.
 */
#ifndef MCPP_OPENSSL_CONFIGURATION_DISPATCH_H
# define MCPP_OPENSSL_CONFIGURATION_DISPATCH_H

# if !defined(__LP64__) && !defined(_WIN64)
#  error "mcpplibs/openssl supports 64-bit targets only"
# endif

# if defined(_WIN32)
#  include <openssl/configuration_win64.h>
# elif defined(__APPLE__)
#  include <TargetConditionals.h>
#  if TARGET_OS_OSX && defined(__aarch64__)
#   include <openssl/configuration_darwin_arm64.h>
#  elif TARGET_OS_OSX && defined(__x86_64__)
#   include <openssl/configuration_darwin_x86_64.h>
#  else
#   include <openssl/configuration_unix64.h>
#  endif
# elif defined(__linux__) && defined(__x86_64__)
#  include <openssl/configuration_linux_x86_64.h>
# elif defined(__linux__) && defined(__aarch64__)
#  include <openssl/configuration_linux_aarch64.h>
# else
#  include <openssl/configuration_unix64.h>
# endif

/*
 * The default install locations belong to the target, not to the machine the
 * files were generated on; OpenSSL's Makefile passes them as string-literal -D
 * options, which a package manifest cannot carry portably. They are defined here
 * for the library's own sources only (the manifest defines MCPP_OPENSSL_BUILDING
 * for them), so a program that includes this header never sees them.
 */
# if defined(MCPP_OPENSSL_BUILDING)
#  if defined(_WIN32)
#   define OPENSSLDIR "C:/Program Files/Common Files/SSL"
#   define ENGINESDIR "C:/Program Files/OpenSSL/lib/engines-3"
#   define MODULESDIR "C:/Program Files/OpenSSL/lib/ossl-modules"
#  else
#   define OPENSSLDIR "/usr/local/ssl"
#   define ENGINESDIR "/usr/local/lib/engines-3"
#   define MODULESDIR "/usr/local/lib/ossl-modules"
#  endif
# endif

#endif /* MCPP_OPENSSL_CONFIGURATION_DISPATCH_H */
