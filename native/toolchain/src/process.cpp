#include "qfli_toolchain/internal.hpp"
#include <array>
#include <cerrno>
#include <csignal>
#include <fcntl.h>
#include <poll.h>
#include <sys/wait.h>
#include <unistd.h>

namespace qfli::toolchain {
namespace {
bool pipe_pair(Fd& read, Fd& write) {
  int descriptors[2]{};
  if (::pipe2(descriptors, O_CLOEXEC) != 0) return false;
  read.reset(descriptors[0]);
  write.reset(descriptors[1]);
  return true;
}
bool nonblocking(int fd) {
  const int flags = ::fcntl(fd, F_GETFL);
  return flags >= 0 && ::fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}
}  // namespace
ProcessResult capture_vm(const std::string& native, const std::string& cwd,
                         const std::vector<std::string>& arguments,
                         const std::vector<std::string>& environment,
                         std::string_view input, Deadline deadline, EventWriter& writer, int output_fd) {
  Fd in_read, in_write, out_read, out_write, err_read, err_write, launch_read, launch_write;
  if (!pipe_pair(in_read, in_write) || !pipe_pair(out_read, out_write) ||
      !pipe_pair(err_read, err_write) || !pipe_pair(launch_read, launch_write)) return {2, "internal"};
  if (!nonblocking(in_write.get()) || !nonblocking(out_read.get()) ||
      !nonblocking(err_read.get()) || !nonblocking(launch_read.get())) return {2, "internal"};
  if (std::chrono::steady_clock::now() >= deadline) return {124, "timeout"};
  const pid_t child = ::fork();
  if (child < 0) return {2, "internal"};
  if (child == 0) {
    if (::dup2(in_read.get(), STDIN_FILENO) < 0 || ::dup2(out_write.get(), STDOUT_FILENO) < 0 ||
        ::dup2(err_write.get(), STDERR_FILENO) < 0) ::_exit(126);
    in_read.reset(); in_write.reset(); out_read.reset(); out_write.reset();
    err_read.reset(); err_write.reset(); launch_read.reset();
    static_cast<void>(::signal(SIGPIPE, SIG_DFL));
    const int code = exec_vm(native, cwd, arguments, environment, output_fd);
    static_cast<void>(write_all(launch_write.get(), "x"));
    ::_exit(code);
  }
  in_read.reset(); out_write.reset(); err_write.reset(); launch_write.reset();
  Utf8Decoder stdout_decoder, stderr_decoder;
  std::array<char, 8192> buffer{};
  std::size_t sent = 0;
  bool reaped = false;
  bool stopping = false;
  int status = 0;
  std::string error;
  auto cleanup_deadline = deadline;
  while (!reaped || out_read || err_read || launch_read) {
    const auto now = std::chrono::steady_clock::now();
    if (!stopping && (now >= deadline || writer.limit() || writer.broken())) {
      error = now >= deadline ? "timeout" : "output_limit";
      if (!reaped) static_cast<void>(::kill(child, SIGKILL));
      in_write.reset();
      stopping = true;
      cleanup_deadline = now + std::chrono::milliseconds(200);
    }
    if (stopping && now >= cleanup_deadline && reaped) {
      out_read.reset(); err_read.reset(); launch_read.reset();
      break;
    }
    if (sent == input.size()) in_write.reset();
    std::array<pollfd, 4> descriptors{{
        {out_read.get(), POLLIN, 0}, {err_read.get(), POLLIN, 0},
        {in_write.get(), POLLOUT, 0}, {launch_read.get(), POLLIN, 0}}};
    const int ready = ::poll(descriptors.data(), static_cast<nfds_t>(descriptors.size()), 20);
    if (ready < 0 && errno != EINTR) {
      error = "internal";
      if (!reaped) static_cast<void>(::kill(child, SIGKILL));
      stopping = true;
      cleanup_deadline = now + std::chrono::milliseconds(200);
    }
    for (std::size_t index = 0; index < 2; ++index) {
      Fd& fd = index == 0 ? out_read : err_read;
      auto& decoder = index == 0 ? stdout_decoder : stderr_decoder;
      const std::string_view stream = index == 0 ? "stdout" : "stderr";
      if (!fd || descriptors[index].revents == 0) continue;
      const auto count = ::read(fd.get(), buffer.data(), buffer.size());
      if (count > 0) {
        const auto decoded = decoder.push(std::string_view(buffer.data(), static_cast<std::size_t>(count)));
        static_cast<void>(writer.text(stream, decoded));
      } else if (count == 0 || (count < 0 && errno != EAGAIN && errno != EINTR)) {
        static_cast<void>(writer.text(stream, decoder.push({}, true)));
        if (count < 0) error = "internal";
        fd.reset();
      }
    }
    if (in_write && descriptors[2].revents != 0) {
      const auto count = ::write(in_write.get(), input.data() + sent, input.size() - sent);
      if (count > 0) sent += static_cast<std::size_t>(count);
      else if (count < 0 && errno != EINTR && errno != EAGAIN) in_write.reset();
    }
    if (launch_read && descriptors[3].revents != 0) {
      char marker = 0;
      const auto count = ::read(launch_read.get(), &marker, 1);
      if (count > 0 && error.empty()) error = "toolchain_unavailable";
      if (count >= 0 || (errno != EINTR && errno != EAGAIN)) launch_read.reset();
    }
    if (!reaped) {
      const pid_t waited = ::waitpid(child, &status, WNOHANG);
      if (waited == child) reaped = true;
      else if (waited < 0 && errno != EINTR) { reaped = true; error = "internal"; }
    }
  }
  if ((writer.limit() || writer.broken()) && error.empty()) error = "output_limit";
  if (error == "timeout") return {124, error};
  if (error == "output_limit") return {2, error};
  if (!error.empty()) return {2, error};
  if (WIFEXITED(status)) return {WEXITSTATUS(status), {}};
  return {WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 2, "run_failed"};
}
}  // namespace qfli::toolchain
