/* mcpplibs/openssl: platform dispatch for OpenSSL's generated dso_conf.h. */
#ifndef MCPP_OPENSSL_DISPATCH_DSO_CONF_H
# define MCPP_OPENSSL_DISPATCH_DSO_CONF_H
# if defined(_WIN32)
#  include "dso_conf_win64.h"
# elif defined(__APPLE__)
#  include <TargetConditionals.h>
#  if TARGET_OS_OSX && defined(__aarch64__)
#   include "dso_conf_darwin_arm64.h"
#  elif TARGET_OS_OSX && defined(__x86_64__)
#   include "dso_conf_darwin_x86_64.h"
#  else
#   include "dso_conf_unix64.h"
#  endif
# elif defined(__linux__) && defined(__x86_64__)
#  include "dso_conf_linux_x86_64.h"
# elif defined(__linux__) && defined(__aarch64__)
#  include "dso_conf_linux_aarch64.h"
# else
#  include "dso_conf_unix64.h"
# endif
#endif
