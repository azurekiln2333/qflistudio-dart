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
// Check the complete decoded package string: ASCII letter-leading dotted
// segments, at least two segments and 3..223 UTF-8 bytes. Catalog and installed
// package identity checks belong to Next before launch, not this syntax gate.
bool lease_package(std::string_view value) {
  if (value.size() < 3 || value.size() > 223) return false;
  bool segment_start = true;
  bool dotted = false;
  for (const char ch : value) {
    const bool letter = (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z');
    if (segment_start) {
      if (!letter) return false;
      segment_start = false;
    } else if (ch == '.') {
      segment_start = true;
      dotted = true;
    } else if (!letter && (ch < '0' || ch > '9') && ch != '_') {
      return false;
    }
  }
  return dotted && !segment_start;
}
// Canonical positive decimal-string longVersionCode: ^[1-9][0-9]{0,18}$ with a
// numerical value at most 9223372036854775807. Zero, leading zero, sign,
// whitespace, decimal point, exponent and overflow are invalid lease values.
// The lease keeps this value as a string; the grammar is the toolchain
// protocol's restriction and makes no claim about all Android packages.
bool toolchain_version(std::string_view value) {
  if (value.empty() || value.size() > 19 || value.front() < '1' || value.front() > '9') return false;
  if (!std::all_of(value.begin(), value.end(), [](char c) { return c >= '0' && c <= '9'; })) return false;
  return value.size() < 19 || value <= "9223372036854775807";
}
bool safe_text(const std::string* value, std::size_t maximum) {
  return value != nullptr && !value->empty() && value->size() <= maximum &&
         is_valid_utf8(*value) && value->find('\0') == std::string::npos;
}
bool control_byte(char raw) {
  const auto ch = static_cast<unsigned char>(raw);
  return ch < 0x20U || ch == 0x7fU;
}
// projectRoot, outputDir and assetsRoot name absolute canonical directories.
// Reject relative paths, control bytes, empty/./.. segments and a trailing slash
// before any filesystem call.
bool canonical_directory_path(const std::string* value) {
  if (!safe_text(value, 4096) || value->front() != '/') return false;
  if (std::any_of(value->begin(), value->end(), control_byte)) return false;
  if (value->size() == 1) return true;
  if (value->back() == '/') return false;
  std::size_t start = 1;
  while (start < value->size()) {
    const auto end = value->find('/', start);
    const auto part = value->substr(start, end == std::string::npos ? end : end - start);
    if (part.empty() || part == "." || part == "..") return false;
    if (end == std::string::npos) break;
    start = end + 1;
  }
  return true;
}
// entry is a canonical relative project file path: at most 240 UTF-8 bytes, no
// absolute/drive prefix, no colon, backslash, control byte or empty/./..
// segment. The action opens each component with O_NOFOLLOW afterwards.
bool entry_path(const std::string* value) {
  if (!safe_text(value, 240) || value->back() == '/') return false;
  if (std::any_of(value->begin(), value->end(), [](char raw) {
        return control_byte(raw) || raw == '\\' || raw == ':';
      })) return false;
  std::size_t start = 0;
  while (start < value->size()) {
    const auto end = value->find('/', start);
    const auto part = value->substr(start, end == std::string::npos ? end : end - start);
    if (part.empty() || part == "." || part == "..") return false;
    if (end == std::string::npos) break;
    start = end + 1;
  }
  return true;
}
}  // namespace

RequestParseResult parse_action_request(std::string_view input) {
  RequestParseResult result;
  auto parsed = parse_json(input, kMaxRequestBytes, JsonNumbers::Any);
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
  if (package == nullptr || !lease_package(*package) ||
      ver == nullptr || !toolchain_version(*ver) || abi == nullptr ||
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
  if (!canonical_directory_path(project) || !entry_path(entry) ||
      !canonical_directory_path(output) || !canonical_directory_path(assets)) return result;
  request.project_root = *project;
  request.entry = *entry;
  request.output_dir = *output;
  request.assets_root = *assets;
  const auto* timeout = root.get("timeoutMs");
  const auto* present = root.get("stdinPresent");
  const auto* args = root.get("argv");
  // Lexical JSON number tokens such as 1000.5, 1000.0 and 1e3 parse in
  // JsonNumbers::Any mode without rounding. Integer-only fields accept only an
  // int64 value inside their declared range, so those tokens are semantic
  // bad_request after correlation and never reach the request struct.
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
