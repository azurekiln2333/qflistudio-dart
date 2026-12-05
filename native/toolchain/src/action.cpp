#include "qfli_toolchain/internal.hpp"
#include <csignal>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace qfli::toolchain {
namespace {
int reject() {
  static_cast<void>(write_all(STDERR_FILENO, "qfli toolchain: request rejected\n"));
  return 2;
}
int fail(EventWriter& writer, std::string_view code, int exit_code = 2) {
  return writer.terminal(exit_code, code, "Dart toolchain action failed") ? exit_code : 2;
}
bool current_abi(const std::string& abi) {
#if defined(__aarch64__)
  return abi == "arm64-v8a";
#elif defined(__x86_64__)
  return abi == "x86_64";
#else
  static_cast<void>(abi);
  return false;
#endif
}
}  // namespace
int run_action(int argc, char** argv) {
  static_cast<void>(::signal(SIGPIPE, SIG_IGN));
  const auto started = std::chrono::steady_clock::now();
  if (argc != 3 || std::string_view(argv[1]) != "--qfli-request") return reject();
  std::string bytes;
  if (!read_request(argv[2], bytes)) return reject();
  const auto parsed = parse_action_request(bytes);
  // The lease ABI is part of trusted correlation: the compiled ABI must match
  // the lease before `accepted`. This is not a post-accept semantic error.
  if (!parsed.correlated || !current_abi(parsed.request.lease.abi)) return reject();
  const auto& request = parsed.request;
  EventWriter writer(request.session_id);
  if (!writer.accepted(request.lease)) return 2;
  try {
  if (!parsed.ok) return fail(writer, parsed.error);
  const auto deadline = started + std::chrono::milliseconds(request.timeout_ms);
  auto project = open_directory(request.project_root);
  auto output = open_directory(request.output_dir, true);
  auto assets = open_directory(request.assets_root);
  const auto sdk = request.assets_root + "/dart-sdk";
  std::string packages, native;
  if (!project || !output || !assets || !sdk_directory(sdk) ||
      !resolve_entry(request.project_root, request.entry, request.action == "compile", packages)) {
    return fail(writer, "bad_request");
  }
  if (!executable_directory(native)) return fail(writer, "toolchain_unavailable");
  auto native_root = open_directory(native);
  auto vm = open_relative(native_root.get(), "libqfli_dartvm.so", O_RDONLY | O_NONBLOCK);
  struct stat vm_status{};
  if (!vm || ::fstat(vm.get(), &vm_status) != 0 || !S_ISREG(vm_status.st_mode) ||
      (vm_status.st_mode & 0111) == 0) return fail(writer, "toolchain_unavailable");
  struct stat existing{};
  if (request.action == "compile" &&
      ::fstatat(output.get(), "program.dill", &existing, AT_SYMLINK_NOFOLLOW) == 0) {
    return fail(writer, "bad_request");
  }
  std::string input;
  if (!read_input(input, deadline)) {
    return std::chrono::steady_clock::now() >= deadline ? fail(writer, "timeout", 124) :
        fail(writer, "bad_request");
  }
  if ((!request.stdin_present || request.action == "compile") && !input.empty()) {
    return fail(writer, "bad_request");
  }
  if (std::chrono::steady_clock::now() >= deadline) return fail(writer, "timeout", 124);
  const auto entry = request.project_root + "/" + request.entry;
  Fd reserved;
  struct stat reserved_status{};
  if (request.action == "compile") {
    reserved = open_relative(output.get(), "program.dill", O_RDWR | O_CREAT | O_EXCL, 0600);
    if (!reserved || ::fstat(reserved.get(), &reserved_status) != 0) return fail(writer, "bad_request");
  }
  const auto artifact_target = "/proc/self/fd/" + std::to_string(reserved.get());
  auto arguments = request.action == "run" ? build_run_arguments(entry, packages) :
      build_kernel_arguments(entry, artifact_target, packages);
  arguments.insert(arguments.end(), request.argv.begin(), request.argv.end());
  const auto result = capture_vm(native, request.project_root, arguments,
                                  vm_environment(sdk, native), input, deadline, writer, reserved.get());
  if (!result.error.empty()) return fail(writer, result.error, result.exit_code);
  if (request.action == "compile") {
    if (result.exit_code != 0) return fail(writer, "compile_failed", result.exit_code);
    auto artifact = open_relative(output.get(), "program.dill", O_RDONLY | O_NONBLOCK);
    struct stat status{};
    if (!artifact || ::fstat(artifact.get(), &status) != 0 || status.st_nlink != 1 ||
        status.st_uid != ::geteuid() || status.st_dev != reserved_status.st_dev ||
        status.st_ino != reserved_status.st_ino) return fail(writer, "payload_integrity");
    std::size_t size = 0;
    bool kernel = false;
    const auto digest = hash_file(reserved.get(), size, kernel);
    struct stat published{};
    if (digest.empty() || !kernel || ::fstatat(output.get(), "program.dill", &published,
        AT_SYMLINK_NOFOLLOW) != 0 || !S_ISREG(published.st_mode) ||
        published.st_dev != reserved_status.st_dev || published.st_ino != reserved_status.st_ino ||
        published.st_nlink != 1) return fail(writer, "payload_integrity");
    const auto descriptor = "{\"id\":\"kernel\",\"path\":\"program.dill\",\"type\":\"dart-kernel\",\"size\":" +
        std::to_string(size) + ",\"sha256\":" + json_quote(digest) +
        ",\"abi\":\"none\",\"runMode\":\"vm\"}";
    if (!writer.artifact(descriptor)) return fail(writer, "output_limit");
  }
  return writer.terminal(result.exit_code) ? result.exit_code : 2;
  } catch (...) {
    return fail(writer, "internal");
  }
}
}  // namespace qfli::toolchain
