#pragma once
#include "qfli_toolchain/toolchain.hpp"
#include <chrono>
#include <functional>
#include <string>
#include <sys/types.h>
#include <utility>

namespace qfli::toolchain {
class Fd {
 public:
  explicit Fd(int value = -1) : value_(value) {}
  ~Fd();
  Fd(const Fd&) = delete;
  Fd& operator=(const Fd&) = delete;
  Fd(Fd&& other) noexcept : value_(other.release()) {}
  Fd& operator=(Fd&& other) noexcept;
  int get() const { return value_; }
  explicit operator bool() const { return value_ >= 0; }
  int release() { return std::exchange(value_, -1); }
  void reset(int value = -1);
 private:
  int value_;
};
using Deadline = std::chrono::steady_clock::time_point;
bool write_all(int fd, std::string_view bytes);
bool relative_path(std::string_view path);
Fd open_directory(const std::string& path, bool private_owned = false);
Fd open_relative(int root, const std::string& path, int flags, mode_t mode = 0);
bool regular_file(int fd);
bool read_request(const std::string& path, std::string& bytes);
bool read_input(std::string& bytes, Deadline deadline);
bool executable_directory(std::string& path);
bool resolve_entry(const std::string& project, const std::string& entry,
                   bool compile, std::string& packages);
bool sdk_directory(const std::string& root);
std::vector<std::string> vm_environment(const std::string& sdk, const std::string& native);
std::string lease_json(const Lease& lease);
std::string hash_file(int fd, std::size_t& size, bool& kernel);

class Utf8Decoder {
 public:
  std::string push(std::string_view bytes, bool final = false);
 private:
  std::string pending_;
};
class EventWriter {
 public:
  explicit EventWriter(std::string session, std::size_t event_limit = kMaxEvents,
                       int output_fd = 1)
      : session_(std::move(session)), event_limit_(event_limit < kMaxEvents ? event_limit : kMaxEvents),
        output_fd_(output_fd) {}
  bool accepted(const Lease& lease);
  bool text(std::string_view stream, std::string_view text);
  bool artifact(std::string_view descriptor);
  bool terminal(int exit_code, std::string_view code = {}, std::string_view message = {});
  bool limit() const { return limited_; }
  bool broken() const { return broken_; }
 private:
  bool emit(std::string_view event, std::string_view fields, bool reserved = false);
  std::string session_;
  std::size_t event_limit_;
  int output_fd_;
  std::size_t sequence_ = 0;
  std::size_t transport_ = 0;
  std::size_t retained_ = 0;
  bool truncated_ = false;
  bool limited_ = false;
  bool broken_ = false;
  bool terminal_ = false;
};
struct ProcessResult {
  int exit_code = 2;
  std::string error;
};
ProcessResult capture_vm(const std::string& native, const std::string& cwd,
                         const std::vector<std::string>& arguments,
                         const std::vector<std::string>& environment,
                         std::string_view input, Deadline deadline, EventWriter& writer,
                         int output_fd = -1);
int exec_vm(const std::string& native, const std::string& cwd,
            const std::vector<std::string>& arguments,
            const std::vector<std::string>& environment, int output_fd = -1);
}  // namespace qfli::toolchain
