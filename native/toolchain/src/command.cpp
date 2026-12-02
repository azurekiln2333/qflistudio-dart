#include "qfli_toolchain/internal.hpp"
#include <array>
#include <cstdlib>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace qfli::toolchain {
namespace {
int command_error() {
  static_cast<void>(write_all(STDERR_FILENO, "qfli dart: unsupported command or invalid paths\n"));
  return 2;
}
bool relative_to(const std::string& root, const std::string& path, std::string& relative) {
  if (path.empty()) return false;
  if (path.front() != '/') relative = path;
  else {
    const auto prefix = root == "/" ? root : root + "/";
    if (path.compare(0, prefix.size(), prefix) != 0) return false;
    relative = path.substr(prefix.size());
  }
  return relative_path(relative);
}
}  // namespace
int run_command(int argc, char** argv) {
  const bool run = argc >= 3 && std::string_view(argv[1]) == "run";
  const bool kernel = argc == 6 && std::string_view(argv[1]) == "compile" &&
      std::string_view(argv[2]) == "kernel" && std::string_view(argv[4]) == "-o";
  if (!run && !kernel) return command_error();
  std::array<char, 4097> buffer{};
  if (::getcwd(buffer.data(), buffer.size()) == nullptr) return command_error();
  const std::string project(buffer.data());
  std::string entry;
  if (!relative_to(project, argv[run ? 2 : 3], entry)) return command_error();
  std::string packages;
  if (!resolve_entry(project, entry, kernel, packages)) return command_error();
  const char* dart_sdk = ::getenv("DART_SDK");
  const char* qfli_sdk = ::getenv("QFLI_DART_SDK");
  if (dart_sdk == nullptr || qfli_sdk == nullptr || std::string_view(dart_sdk) != qfli_sdk ||
      !sdk_directory(dart_sdk)) return command_error();
  std::string native;
  if (!executable_directory(native)) return command_error();
  std::string output;
  Fd reserved;
  if (kernel) {
    const std::string requested(argv[5]);
    if (requested.empty()) return command_error();
    output = requested.front() == '/' ? requested : project + "/" + requested;
    const auto slash = output.rfind('/');
    auto parent = open_directory(slash == 0 ? "/" : output.substr(0, slash));
    if (!parent || slash + 1 == output.size()) return command_error();
    reserved = open_relative(parent.get(), output.substr(slash + 1), O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (!reserved) return command_error();
  }
  auto arguments = run ? build_run_arguments(project + "/" + entry, packages) :
      build_kernel_arguments(project + "/" + entry,
          "/proc/self/fd/" + std::to_string(reserved.get()), packages);
  std::size_t argument_bytes = 0;
  if (run) {
    if (argc - 3 > static_cast<int>(kMaxArgvCount)) return command_error();
    for (int index = 3; index < argc; ++index) {
      const std::string argument(argv[index]);
      if (!is_valid_utf8(argument) || argument.size() > kMaxArgumentBytes ||
          argument.size() > kMaxArgvBytes - argument_bytes) return command_error();
      argument_bytes += argument.size();
      arguments.push_back(argument);
    }
  }
  const int result = exec_vm(native, project, arguments, vm_environment(dart_sdk, native), reserved.get());
  static_cast<void>(write_all(STDERR_FILENO, "qfli dart: installed VM unavailable\n"));
  return result;
}
}  // namespace qfli::toolchain
