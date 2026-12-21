/* mcpplibs/openssl: platform dispatch for OpenSSL's generated bn_conf.h. */
#ifndef MCPP_OPENSSL_DISPATCH_BN_CONF_H
# define MCPP_OPENSSL_DISPATCH_BN_CONF_H
# if defined(_WIN32)
#  include "bn_conf_win64.h"
# elif defined(__APPLE__)
#  include "bn_conf_darwin64.h"
# else
#  include "bn_conf_unix64.h"
# endif
#endif
