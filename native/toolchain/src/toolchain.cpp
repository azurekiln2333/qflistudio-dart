#include "qfli_toolchain/toolchain.hpp"

#include <algorithm>
#include <initializer_list>
#include <limits>

namespace qfli::toolchain {
namespace {
bool closed(const Json& value, std::initializer_list<std::string_view> keys) {
  const auto* object = value.object();
  if (object == nullptr) return false;
  for (const auto& field : *object) {
    if (std::find(keys.begin(), keys.end(), field.first) == keys.end()) return false;
  }
  return true;
}
const std::string* text(const Json& value, std::string_view key) {
  const auto* field = value.get(key);
  return field == nullptr ? nullptr : field->string();
}
bool hex(std::string_view value, std::size_t size) {
  return value.size() == size && std::all_of(value.begin(), value.end(), [](char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
  });
}
bool version(std::string_view value) {
  if (value.empty() || value.size() > 19 || (value.size() > 1 && value[0] == '0')) return false;
  if (!std::all_of(value.begin(), value.end(), [](char c) { return c >= '0' && c <= '9'; })) return false;
  return value.size() < 19 || value <= "9223372036854775807";
}
bool safe_text(const std::string* value, std::size_t maximum) {
  return value != nullptr && !value->empty() && value->size() <= maximum &&
         value->find('\0') == std::string::npos;
}
}  // namespace

RequestParseResult parse_action_request(std::string_view input) {
  RequestParseResult result;
  auto parsed = parse_json(input, kMaxRequestBytes);
  if (!parsed.ok || !closed(parsed.value, {"protocol", "sessionId", "action", "language",
      "projectRoot", "entry", "outputDir", "assetsRoot", "timeoutMs", "stdinPresent",
      "argv", "lease", "options"})) return result;
  const auto& root = parsed.value;
  const auto* protocol = text(root, "protocol");
  const auto* session = text(root, "sessionId");
  const auto* lease = root.get("lease");
  if (protocol == nullptr || *protocol != "qfli-toolchain/1" || session == nullptr ||
      !is_session_id(*session) || lease == nullptr || !closed(*lease,
      {"packageName", "longVersionCode", "abi", "manifestSha256"})) return result;
  const auto* package = text(*lease, "packageName");
  const auto* ver = text(*lease, "longVersionCode");
  const auto* abi = text(*lease, "abi");
  const auto* hash = text(*lease, "manifestSha256");
  if (package == nullptr || *package != "com.azurekiln.qfli.dart.toolchain" ||
      ver == nullptr || !version(*ver) || abi == nullptr ||
      (*abi != "arm64-v8a" && *abi != "x86_64") || hash == nullptr || !hex(*hash, 64)) return result;
  result.correlated = true;
  result.request.session_id = *session;
  result.request.lease = {*package, *ver, *abi, *hash};
  result.error = "bad_request";
  auto& request = result.request;
  const auto* action = text(root, "action");
  const auto* language = text(root, "language");
  if (!safe_text(action, 48) || !safe_text(language, 48)) return result;
  if (*action != "run" && *action != "compile") {
    result.error = "unsupported_action";
    return result;
  }
  if (*language != "dart") {
    result.error = "unsupported_language";
    return result;
  }
  request.action = *action;
  request.language = *language;
  const auto* project = text(root, "projectRoot");
  const auto* entry = text(root, "entry");
  const auto* output = text(root, "outputDir");
  const auto* assets = text(root, "assetsRoot");
  if (!safe_text(project, 4096) || !safe_text(entry, 240) ||
      !safe_text(output, 4096) || !safe_text(assets, 4096)) return result;
  request.project_root = *project;
  request.entry = *entry;
  request.output_dir = *output;
  request.assets_root = *assets;
  const auto* timeout = root.get("timeoutMs");
  const auto* present = root.get("stdinPresent");
  const auto* args = root.get("argv");
  if (timeout == nullptr || timeout->integer() == nullptr || *timeout->integer() < 1000 ||
      *timeout->integer() > 120000 || present == nullptr ||
      !std::holds_alternative<bool>(present->value) || args == nullptr ||
      args->array() == nullptr || args->array()->size() > kMaxArgvCount) return result;
  request.timeout_ms = *timeout->integer();
  request.stdin_present = std::get<bool>(present->value);
  if (request.action == "compile" && request.stdin_present) return result;
  std::size_t bytes = 0;
  for (const auto& arg : *args->array()) {
    const auto* str = arg.string();
    if (str == nullptr || str->size() > kMaxArgumentBytes || str->find('\0') != std::string::npos ||
        str->size() > kMaxArgvBytes - bytes) return result;
    bytes += str->size();
    request.argv.push_back(*str);
  }
  if (request.action == "compile" && !request.argv.empty()) return result;
  const auto* options = root.get("options");
  if (options != nullptr && (!options->is_object() || !options->object()->empty())) return result;
  result.ok = true;
  result.error.clear();
  return result;
}

std::vector<std::string> build_run_arguments(std::string_view entry, std::string_view packages) {
  std::vector<std::string> result{"--disable-dart-dev"};
  if (!packages.empty()) result.push_back("--packages=" + std::string(packages));
  result.emplace_back(entry);
  return result;
}
std::vector<std::string> build_kernel_arguments(std::string_view entry, std::string_view artifact,
                                                 std::string_view packages) {
  std::vector<std::string> result{"--disable-dart-dev"};
  if (!packages.empty()) result.push_back("--packages=" + std::string(packages));
  result.emplace_back("--snapshot-kind=kernel");
  result.push_back("--snapshot=" + std::string(artifact));
  result.emplace_back(entry);
  return result;
}
}  // namespace qfli::toolchain
