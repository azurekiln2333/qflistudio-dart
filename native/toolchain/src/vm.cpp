#include "qfli_toolchain/internal.hpp"
#include <cerrno>
#include <cstdlib>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace qfli::toolchain {
std::vector<std::string> vm_environment(const std::string& sdk, const std::string& native) {
  std::vector<std::string> result;
  for (const char* name : {"HOME", "TMPDIR", "PATH", "ANDROID_ROOT", "ANDROID_DATA",
       "ANDROID_ART_ROOT", "ANDROID_I18N_ROOT", "ANDROID_TZDATA_ROOT"}) {
    const char* value = ::getenv(name);
    if (value != nullptr) result.push_back(std::string(name) + "=" + value);
  }
  result.emplace_back("LANG=C.UTF-8");
  result.emplace_back("LC_ALL=C.UTF-8");
  result.push_back("DART_SDK=" + sdk);
  result.push_back("QFLI_DART_SDK=" + sdk);
  result.push_back("LD_LIBRARY_PATH=" + native);
  return result;
}
int exec_vm(const std::string& native, const std::string& cwd,
            const std::vector<std::string>& arguments,
            const std::vector<std::string>& environment, int output_fd) {
  const std::string executable = native + "/libqfli_dartvm.so";
  auto directory = open_directory(native);
  if (!directory) return 126;
  auto file = open_relative(directory.get(), "libqfli_dartvm.so", O_RDONLY | O_NONBLOCK);
  struct stat status{};
  if (!file || ::fstat(file.get(), &status) != 0 || !S_ISREG(status.st_mode) ||
      (status.st_mode & 0111) == 0) return 126;
  std::vector<char*> argv;
  argv.reserve(arguments.size() + 2);
  argv.push_back(const_cast<char*>(executable.c_str()));
  for (const auto& argument : arguments) argv.push_back(const_cast<char*>(argument.c_str()));
  argv.push_back(nullptr);
  std::vector<char*> env;
  env.reserve(environment.size() + 1);
  for (const auto& item : environment) env.push_back(const_cast<char*>(item.c_str()));
  env.push_back(nullptr);
  if (::chdir(cwd.c_str()) != 0) return 126;
  if (output_fd >= 0) {
    const int flags = ::fcntl(output_fd, F_GETFD);
    if (flags < 0 || ::fcntl(output_fd, F_SETFD, flags & ~FD_CLOEXEC) != 0) return 126;
  }
  ::execve(executable.c_str(), argv.data(), env.data());
  return errno == ENOENT ? 127 : 126;
}
}  // namespace qfli::toolchain
