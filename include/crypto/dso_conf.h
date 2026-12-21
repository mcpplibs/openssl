/* mcpplibs/openssl: platform dispatch for OpenSSL's generated dso_conf.h. */
#ifndef MCPP_OPENSSL_DISPATCH_DSO_CONF_H
# define MCPP_OPENSSL_DISPATCH_DSO_CONF_H
# if defined(_WIN32)
#  include "dso_conf_win64.h"
# elif defined(__APPLE__)
#  include "dso_conf_darwin64.h"
# else
#  include "dso_conf_unix64.h"
# endif
#endif
