#include "qfli_toolchain/internal.hpp"
#include <algorithm>
#include <unistd.h>

namespace qfli::toolchain {
std::string lease_json(const Lease& lease) {
  return "{\"packageName\":" + json_quote(lease.package_name) +
      ",\"longVersionCode\":" + json_quote(lease.long_version_code) +
      ",\"abi\":" + json_quote(lease.abi) +
      ",\"manifestSha256\":" + json_quote(lease.manifest_sha256) + "}";
}
std::string Utf8Decoder::push(std::string_view bytes, bool final) {
  pending_.append(bytes);
  std::string output;
  std::size_t index = 0;
  while (index < pending_.size()) {
    const auto first = static_cast<unsigned char>(pending_[index]);
    std::size_t length = 0;
    if (first < 0x80U) length = 1;
    else if (first >= 0xc2U && first <= 0xdfU) length = 2;
    else if (first >= 0xe0U && first <= 0xefU) length = 3;
    else if (first >= 0xf0U && first <= 0xf4U) length = 4;
    if (length == 0) { output += "\xef\xbf\xbd"; ++index; continue; }
    std::size_t valid = 1;
    while (valid < length && index + valid < pending_.size()) {
      const auto next = static_cast<unsigned char>(pending_[index + valid]);
      if (next < 0x80U || next > 0xbfU || (valid == 1 &&
          ((first == 0xe0U && next < 0xa0U) || (first == 0xedU && next > 0x9fU) ||
           (first == 0xf0U && next < 0x90U) || (first == 0xf4U && next > 0x8fU)))) break;
      ++valid;
    }
    if (valid == length) {
      output.append(pending_, index, length);
      index += length;
    } else if (index + valid == pending_.size() && !final) {
      break;
    } else {
      output += "\xef\xbf\xbd";
      index += valid;
    }
  }
  pending_.erase(0, index);
  return output;
}
namespace {
std::size_t prefix(std::string_view value, std::size_t maximum) {
  auto count = std::min(value.size(), maximum);
  if (count < value.size()) {
    while (count > 0 && (static_cast<unsigned char>(value[count]) & 0xc0U) == 0x80U) --count;
  }
  return count;
}
}  // namespace
bool EventWriter::emit(std::string_view event, std::string_view fields, bool reserved) {
  if (terminal_ || broken_) return false;
  const std::string line = "{\"protocol\":\"qfli-toolchain/1\",\"sessionId\":" +
      json_quote(session_) + ",\"seq\":" + std::to_string(sequence_ + 1) +
      ",\"event\":" + json_quote(event) + std::string(fields) + "}\n";
  const std::size_t reserve = reserved ? 0 : 4096;
  const std::size_t event_reserve = reserved ? 0 : 2;
  if (line.size() > kMaxEventLineBytes || line.size() > kMaxTransportBytes - transport_ ||
      kMaxTransportBytes - transport_ - line.size() < reserve ||
      sequence_ + event_reserve >= event_limit_) {
    limited_ = true;
    return false;
  }
  ++sequence_;
  transport_ += line.size();
  if (!write_all(output_fd_, line)) { broken_ = true; return false; }
  return true;
}
bool EventWriter::accepted(const Lease& lease) {
  return sequence_ == 0 && emit("accepted", ",\"lease\":" + lease_json(lease));
}
bool EventWriter::text(std::string_view stream, std::string_view value) {
  if (truncated_) return true;
  const auto retain = prefix(value, kMaxOutputBytes - retained_);
  if (retain < value.size()) truncated_ = true;
  value = value.substr(0, retain);
  retained_ += retain;
  while (!value.empty()) {
    const auto count = prefix(value, 4096);
    if (count == 0 || !emit(stream, ",\"text\":" + json_quote(value.substr(0, count)))) return false;
    value.remove_prefix(count);
  }
  return true;
}
bool EventWriter::artifact(std::string_view descriptor) {
  return emit("artifact", ",\"artifact\":" + std::string(descriptor), true);
}
bool EventWriter::terminal(int exit_code, std::string_view code, std::string_view message) {
  std::string fields;
  if (!code.empty()) {
    const auto count = truncated_ ? 0 : prefix(message, kMaxOutputBytes - retained_);
    if (count < message.size()) truncated_ = true;
    retained_ += count;
    fields = ",\"code\":" + json_quote(code) + ",\"text\":" + json_quote(message.substr(0, count));
  }
  fields += ",\"exitCode\":" + std::to_string(exit_code) +
      ",\"outputTruncated\":" + (truncated_ ? "true" : "false");
  const bool success = emit(code.empty() ? "done" : "error", fields, true);
  terminal_ = true;
  return success;
}
}  // namespace qfli::toolchain
