#include "qfli_toolchain/internal.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstring>
#include <sys/stat.h>
#include <unistd.h>

namespace qfli::toolchain {
namespace {
constexpr std::array<std::uint32_t, 64> constants{{
  0x428a2f98U,0x71374491U,0xb5c0fbcfU,0xe9b5dba5U,0x3956c25bU,0x59f111f1U,0x923f82a4U,0xab1c5ed5U,
  0xd807aa98U,0x12835b01U,0x243185beU,0x550c7dc3U,0x72be5d74U,0x80deb1feU,0x9bdc06a7U,0xc19bf174U,
  0xe49b69c1U,0xefbe4786U,0x0fc19dc6U,0x240ca1ccU,0x2de92c6fU,0x4a7484aaU,0x5cb0a9dcU,0x76f988daU,
  0x983e5152U,0xa831c66dU,0xb00327c8U,0xbf597fc7U,0xc6e00bf3U,0xd5a79147U,0x06ca6351U,0x14292967U,
  0x27b70a85U,0x2e1b2138U,0x4d2c6dfcU,0x53380d13U,0x650a7354U,0x766a0abbU,0x81c2c92eU,0x92722c85U,
  0xa2bfe8a1U,0xa81a664bU,0xc24b8b70U,0xc76c51a3U,0xd192e819U,0xd6990624U,0xf40e3585U,0x106aa070U,
  0x19a4c116U,0x1e376c08U,0x2748774cU,0x34b0bcb5U,0x391c0cb3U,0x4ed8aa4aU,0x5b9cca4fU,0x682e6ff3U,
  0x748f82eeU,0x78a5636fU,0x84c87814U,0x8cc70208U,0x90befffaU,0xa4506cebU,0xbef9a3f7U,0xc67178f2U}};
std::uint32_t rotate(std::uint32_t value, unsigned int count) {
  return (value >> count) | (value << (32U - count));
}
class Sha256 {
 public:
  void update(const unsigned char* bytes, std::size_t size) {
    total_ += static_cast<std::uint64_t>(size);
    while (size > 0) {
      const auto count = std::min(size, block_.size() - used_);
      std::memcpy(block_.data() + used_, bytes, count);
      used_ += count; bytes += count; size -= count;
      if (used_ == block_.size()) { transform(); used_ = 0; }
    }
  }
  std::string finish() {
    const auto bits = total_ * 8U;
    block_[used_++] = 0x80U;
    if (used_ > 56) {
      while (used_ < 64) block_[used_++] = 0;
      transform(); used_ = 0;
    }
    while (used_ < 56) block_[used_++] = 0;
    for (std::size_t index = 0; index < 8; ++index) {
      block_[63 - index] = static_cast<unsigned char>(bits >> static_cast<unsigned int>(index * 8));
    }
    transform();
    constexpr char digits[] = "0123456789abcdef";
    std::string result;
    for (const auto word : state_) {
      for (unsigned int shift = 32; shift > 0; shift -= 4) result.push_back(digits[(word >> (shift - 4)) & 15U]);
    }
    return result;
  }
 private:
  void transform() {
    std::array<std::uint32_t, 64> words{};
    for (std::size_t index = 0; index < 16; ++index) {
      const auto at = index * 4;
      words[index] = (static_cast<std::uint32_t>(block_[at]) << 24U) |
          (static_cast<std::uint32_t>(block_[at + 1]) << 16U) |
          (static_cast<std::uint32_t>(block_[at + 2]) << 8U) | block_[at + 3];
    }
    for (std::size_t index = 16; index < 64; ++index) {
      const auto a = words[index - 15]; const auto b = words[index - 2];
      const auto s0 = rotate(a, 7) ^ rotate(a, 18) ^ (a >> 3U);
      const auto s1 = rotate(b, 17) ^ rotate(b, 19) ^ (b >> 10U);
      words[index] = words[index - 16] + s0 + words[index - 7] + s1;
    }
    auto a = state_[0]; auto b = state_[1]; auto c = state_[2]; auto d = state_[3];
    auto e = state_[4]; auto f = state_[5]; auto g = state_[6]; auto h = state_[7];
    for (std::size_t index = 0; index < 64; ++index) {
      const auto s1 = rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25);
      const auto choice = (e & f) ^ (~e & g);
      const auto t1 = h + s1 + choice + constants[index] + words[index];
      const auto s0 = rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22);
      const auto majority = (a & b) ^ (a & c) ^ (b & c);
      const auto t2 = s0 + majority;
      h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    state_[0] += a; state_[1] += b; state_[2] += c; state_[3] += d;
    state_[4] += e; state_[5] += f; state_[6] += g; state_[7] += h;
  }
  std::array<std::uint32_t, 8> state_{{0x6a09e667U,0xbb67ae85U,0x3c6ef372U,0xa54ff53aU,
      0x510e527fU,0x9b05688cU,0x1f83d9abU,0x5be0cd19U}};
  std::array<unsigned char, 64> block_{};
  std::size_t used_ = 0;
  std::uint64_t total_ = 0;
};
}  // namespace
std::string hash_file(int fd, std::size_t& size, bool& kernel) {
  struct stat before{}, after{};
  size = 0; kernel = false;
  if (::fstat(fd, &before) != 0 || !S_ISREG(before.st_mode) || before.st_size < 0 ||
      static_cast<std::uint64_t>(before.st_size) > kMaxArtifactBytes || ::lseek(fd, 0, SEEK_SET) < 0) return {};
  Sha256 hash;
  std::array<unsigned char, 8192> bytes{};
  while (true) {
    const auto count = ::read(fd, bytes.data(), bytes.size());
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) return {};
    if (count == 0) break;
    const auto length = static_cast<std::size_t>(count);
    if (length > kMaxArtifactBytes - size) return {};
    if (size == 0 && length >= 4) kernel = bytes[0] == 0x90U && bytes[1] == 0xabU && bytes[2] == 0xcdU && bytes[3] == 0xefU;
    size += length;
    hash.update(bytes.data(), length);
  }
  if (::fstat(fd, &after) != 0 || before.st_size != after.st_size ||
      size != static_cast<std::size_t>(before.st_size) || before.st_mtim.tv_sec != after.st_mtim.tv_sec ||
      before.st_mtim.tv_nsec != after.st_mtim.tv_nsec || before.st_ctim.tv_sec != after.st_ctim.tv_sec ||
      before.st_ctim.tv_nsec != after.st_ctim.tv_nsec) return {};
  return hash.finish();
}
}  // namespace qfli::toolchain
