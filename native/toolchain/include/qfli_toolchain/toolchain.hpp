#pragma once

#include "qfli_toolchain/json.hpp"

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace qfli::toolchain {

constexpr std::size_t kMaxRequestBytes = 64U * 1024U;
constexpr std::size_t kMaxStdinBytes = 1024U * 1024U;
constexpr std::size_t kMaxArgvBytes = 16U * 1024U;
constexpr std::size_t kMaxArgvCount = 64U;
constexpr std::size_t kMaxArgumentBytes = 4096U;
constexpr std::size_t kMaxOutputBytes = 128U * 1024U;
constexpr std::size_t kMaxArtifactBytes = 32U * 1024U * 1024U;
constexpr std::size_t kMaxEventLineBytes = 64U * 1024U;
constexpr std::size_t kMaxTransportBytes = 1024U * 1024U;
constexpr std::size_t kMaxEvents = 8192U;

struct Lease {
  std::string package_name;
  std::string long_version_code;
  std::string abi;
  std::string manifest_sha256;
};

struct ActionRequest {
  std::string session_id;
  std::string action;
  std::string language;
  std::string project_root;
  std::string entry;
  std::string output_dir;
  std::string assets_root;
  std::int64_t timeout_ms = 0;
  bool stdin_present = false;
  std::vector<std::string> argv;
  Lease lease;
};

struct RequestParseResult {
  bool ok = false;
  bool correlated = false;
  ActionRequest request;
  std::string error;
};

RequestParseResult parse_action_request(std::string_view input);
std::vector<std::string> build_run_arguments(std::string_view entry,
                                             std::string_view package_config);
std::vector<std::string> build_kernel_arguments(std::string_view entry,
                                                std::string_view artifact,
                                                std::string_view package_config);
int run_action(int argc, char** argv);
int run_command(int argc, char** argv);

}  // namespace qfli::toolchain
