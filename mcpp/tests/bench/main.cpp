// How fast is this build of OpenSSL, and what CPU does it see? One line per
// operation, `<name> <rate>`, higher is faster, and a `cpu <features>` line.
// parity.py builds this program twice, against the package and
// against OpenSSL's own build of the same version, and compares the two.
#include <openssl/crypto.h>
#include <openssl/evp.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <vector>

template <class Op>
static double per_second(Op&& op, int batch) {
    using clk = std::chrono::steady_clock;
    const auto start = clk::now();
    long n = 0;
    double seconds = 0;
    do {
        for (int i = 0; i < batch; ++i) op();
        n += batch;
        seconds = std::chrono::duration<double>(clk::now() - start).count();
    } while (seconds < 0.5);
    return n / seconds;
}

static bool sign(EVP_PKEY* key) {
    static const unsigned char message[32] = {3};
    unsigned char signature[512];
    size_t length = sizeof signature;
    EVP_MD_CTX* md = EVP_MD_CTX_new();
    const bool ok = EVP_DigestSignInit(md, nullptr, EVP_sha256(), nullptr, key) == 1
        && EVP_DigestSign(md, signature, &length, message, sizeof message) == 1;
    EVP_MD_CTX_free(md);
    return ok;
}

int main() {
    std::vector<unsigned char> in(16384, 7), out(16384 + 32);
    unsigned char key[32] = {1}, iv[12] = {2}, md[64];

    EVP_CIPHER_CTX* c = EVP_CIPHER_CTX_new();
    EVP_EncryptInit_ex(c, EVP_aes_256_gcm(), nullptr, key, iv);
    const double gcm = per_second([&] {
        int len = 0;
        EVP_EncryptInit_ex(c, nullptr, nullptr, nullptr, iv);
        EVP_EncryptUpdate(c, out.data(), &len, in.data(), (int)in.size());
    }, 64);
    EVP_CIPHER_CTX_free(c);
    const double sha = per_second([&] {
        unsigned n = 0;
        EVP_Digest(in.data(), in.size(), md, &n, EVP_sha256(), nullptr);
    }, 64);

    EVP_PKEY* rsa = EVP_PKEY_Q_keygen(nullptr, nullptr, "RSA", static_cast<size_t>(2048));
    EVP_PKEY* ec = EVP_PKEY_Q_keygen(nullptr, nullptr, "EC", "P-256");
    if (!rsa || !ec || !sign(rsa) || !sign(ec)) return 1;
    const double rsa_rate = per_second([&] { sign(rsa); }, 16);
    const double ec_rate = per_second([&] { sign(ec); }, 64);
    EVP_PKEY_free(rsa);
    EVP_PKEY_free(ec);

    // "CPUINFO: OPENSSL_armcap=0xbd": the features the assembly is chosen by.
    const char* info = OpenSSL_version(OPENSSL_CPU_INFO);
    const char* last = std::strrchr(info, ' ');
    std::printf("cpu %s\n", last ? last + 1 : info);
    std::printf("aes-256-gcm %.0f\n", gcm * in.size() / 1e6);
    std::printf("sha-256 %.0f\n", sha * in.size() / 1e6);
    std::printf("rsa-2048-sign %.0f\n", rsa_rate);
    std::printf("ecdsa-p256-sign %.0f\n", ec_rate);
    return 0;
}
