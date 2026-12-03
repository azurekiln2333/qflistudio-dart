#include "qfli_toolchain/internal.hpp"
#include <array>
#include <cerrno>
#include <climits>
#include <fcntl.h>
#include <poll.h>
#include <sys/stat.h>
#include <unistd.h>

namespace qfli::toolchain {
Fd::~Fd() { reset(); }
Fd& Fd::operator=(Fd&& other) noexcept {
  if (this != &other) reset(other.release());
  return *this;
}
void Fd::reset(int value) {
  if (value_ >= 0) static_cast<void>(::close(value_));
  value_ = value;
}
bool write_all(int fd, std::string_view bytes) {
  while (!bytes.empty()) {
    const auto count = ::write(fd, bytes.data(), bytes.size());
    if (count < 0 && errno == EINTR) continue;
    if (count <= 0) return false;
    bytes.remove_prefix(static_cast<std::size_t>(count));
  }
  return true;
}
bool relative_path(std::string_view path) {
  if (path.empty() || path.size() > 4096 || path.front() == '/' || path.back() == '/') return false;
  for (const char raw : path) {
    const auto c = static_cast<unsigned char>(raw);
    if (c < 32U || c == 127U || c == '\\' || c == ':') return false;
  }
  std::size_t start = 0;
  while (start < path.size()) {
    const auto end = path.find('/', start);
    const auto part = path.substr(start, end == std::string_view::npos ? end : end - start);
    if (part.empty() || part == "." || part == "..") return false;
    if (end == std::string_view::npos) break;
    start = end + 1;
  }
  return is_valid_utf8(path);
}
Fd open_relative(int root, const std::string& path, int flags, mode_t mode) {
  if (!relative_path(path)) return Fd{};
  Fd directory(::fcntl(root, F_DUPFD_CLOEXEC, 3));
  if (!directory) return Fd{};
  std::size_t start = 0;
  while (true) {
    const auto end = path.find('/', start);
    const auto part = path.substr(start, end == std::string::npos ? end : end - start);
    if (end == std::string::npos) {
      // The final component keeps its caller-requested access and no-follow
      // flags; ownership, mode and type checks happen on this descriptor.
      return Fd(::openat(directory.get(), part.c_str(), flags | O_NOFOLLOW | O_CLOEXEC, mode));
    }
    // Intermediate components are only traversed. O_PATH needs search
    // (execute) permission, not directory-list permission, so search-only
    // ancestors such as Android /data and /data/user work without widening
    // what the adapter can read.
    directory.reset(::openat(directory.get(), part.c_str(), O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
    if (!directory) return Fd{};
    start = end + 1;
  }
}
Fd open_directory(const std::string& path, bool private_owned) {
  if (path.empty() || path.front() != '/' || path.size() > 4096) return Fd{};
  Fd root(::open("/", O_PATH | O_DIRECTORY | O_CLOEXEC));
  Fd result = path == "/" ? std::move(root) : open_relative(root.get(), path.substr(1), O_RDONLY | O_DIRECTORY);
  struct stat status{};
  if (!result || ::fstat(result.get(), &status) != 0 || !S_ISDIR(status.st_mode)) return Fd{};
  if (private_owned && (status.st_uid != ::geteuid() || (status.st_mode & 07777) != 0700)) return Fd{};
  return result;
}
bool regular_file(int fd) {
  struct stat status{};
  return fd >= 0 && ::fstat(fd, &status) == 0 && S_ISREG(status.st_mode);
}
bool read_request(const std::string& path, std::string& bytes) {
  const auto slash = path.rfind('/');
  if (slash == std::string::npos || slash + 1 == path.size()) return false;
  auto parent = open_directory(slash == 0 ? "/" : path.substr(0, slash), true);
  if (!parent) return false;
  auto file = open_relative(parent.get(), path.substr(slash + 1), O_RDONLY | O_NONBLOCK);
  struct stat status{};
  if (!file || ::fstat(file.get(), &status) != 0 || !S_ISREG(status.st_mode) ||
      status.st_uid != ::geteuid() || (status.st_mode & 07777) != 0600 ||
      status.st_nlink != 1 || status.st_size < 0 ||
      static_cast<std::uint64_t>(status.st_size) > kMaxRequestBytes) return false;
  std::array<char, 4096> buffer{};
  while (true) {
    const auto count = ::read(file.get(), buffer.data(), buffer.size());
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) return false;
    if (count == 0) break;
    const auto size = static_cast<std::size_t>(count);
    if (size > kMaxRequestBytes - bytes.size()) return false;
    bytes.append(buffer.data(), size);
  }
  return bytes.size() == static_cast<std::size_t>(status.st_size);
}
bool read_input(std::string& bytes, Deadline deadline) {
  std::array<char, 8192> buffer{};
  while (std::chrono::steady_clock::now() < deadline) {
    pollfd descriptor{STDIN_FILENO, POLLIN, 0};
    const int ready = ::poll(&descriptor, 1, 20);
    if (ready < 0 && errno == EINTR) continue;
    if (ready < 0 || (descriptor.revents & POLLNVAL) != 0) return false;
    if (ready == 0) continue;
    const auto count = ::read(STDIN_FILENO, buffer.data(), buffer.size());
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) return false;
    if (count == 0) return true;
    const auto size = static_cast<std::size_t>(count);
    if (size > kMaxStdinBytes - bytes.size()) return false;
    bytes.append(buffer.data(), size);
  }
  return false;
}
bool executable_directory(std::string& path) {
  std::array<char, 4097> buffer{};
  const auto count = ::readlink("/proc/self/exe", buffer.data(), buffer.size() - 1);
  if (count <= 0 || static_cast<std::size_t>(count) >= buffer.size() - 1) return false;
  std::string executable(buffer.data(), static_cast<std::size_t>(count));
  const auto slash = executable.rfind('/');
  if (slash == std::string::npos) return false;
  path = slash == 0 ? "/" : executable.substr(0, slash);
  return static_cast<bool>(open_directory(path));
}
bool sdk_directory(const std::string& root) {
  return static_cast<bool>(open_directory(root));
}
bool resolve_entry(const std::string& project, const std::string& entry,
                   bool compile, std::string& packages) {
  // Frozen request entry rule: canonical relative project file, at most 240
  // UTF-8 bytes and no links. The CLI uses this same rule for its ENTRY token.
  if (entry.size() > 240 || !relative_path(entry)) return false;
  const auto dot = entry.rfind('.');
  if (dot == std::string::npos || (entry.substr(dot) != ".dart" &&
      (compile || entry.substr(dot) != ".dill"))) return false;
  auto root = open_directory(project);
  if (!root) return false;
  auto file = open_relative(root.get(), entry, O_RDONLY | O_NONBLOCK);
  if (!file || !regular_file(file.get())) return false;
  struct stat config{};
  if (::fstatat(root.get(), ".dart_tool", &config, AT_SYMLINK_NOFOLLOW) == 0) {
    if (!S_ISDIR(config.st_mode)) return false;
    auto tool = open_relative(root.get(), ".dart_tool", O_RDONLY | O_DIRECTORY);
    if (!tool) return false;
    if (::fstatat(tool.get(), "package_config.json", &config, AT_SYMLINK_NOFOLLOW) == 0) {
      auto pkg = open_relative(tool.get(), "package_config.json", O_RDONLY | O_NONBLOCK);
      if (!pkg || !regular_file(pkg.get())) return false;
      packages = project + "/.dart_tool/package_config.json";
    } else if (errno != ENOENT) return false;
  } else if (errno != ENOENT) return false;
  return true;
}
}  // namespace qfli::toolchain
