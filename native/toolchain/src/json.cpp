#include "qfli_toolchain/json.hpp"

#include <charconv>
#include <limits>
#include <utility>

namespace qfli::toolchain {

bool Json::is_object() const { return std::holds_alternative<Object>(value); }
bool Json::is_array() const { return std::holds_alternative<Array>(value); }
bool Json::is_string() const { return std::holds_alternative<std::string>(value); }
bool Json::is_integer() const { return std::holds_alternative<std::int64_t>(value); }
const Json::Object* Json::object() const { return std::get_if<Object>(&value); }
const Json::Array* Json::array() const { return std::get_if<Array>(&value); }
const std::string* Json::string() const { return std::get_if<std::string>(&value); }
const std::int64_t* Json::integer() const { return std::get_if<std::int64_t>(&value); }
const Json* Json::get(std::string_view key) const {
  const auto* fields = object();
  if (fields == nullptr) return nullptr;
  const auto found = fields->find(key);
  return found == fields->end() ? nullptr : &found->second;
}

namespace {

void append_utf8(std::string& out, std::uint32_t codepoint) {
  if (codepoint <= 0x7fU) {
    out.push_back(static_cast<char>(codepoint));
  } else if (codepoint <= 0x7ffU) {
    out.push_back(static_cast<char>(0xc0U | (codepoint >> 6U)));
    out.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
  } else if (codepoint <= 0xffffU) {
    out.push_back(static_cast<char>(0xe0U | (codepoint >> 12U)));
    out.push_back(static_cast<char>(0x80U | ((codepoint >> 6U) & 0x3fU)));
    out.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
  } else {
    out.push_back(static_cast<char>(0xf0U | (codepoint >> 18U)));
    out.push_back(static_cast<char>(0x80U | ((codepoint >> 12U) & 0x3fU)));
    out.push_back(static_cast<char>(0x80U | ((codepoint >> 6U) & 0x3fU)));
    out.push_back(static_cast<char>(0x80U | (codepoint & 0x3fU)));
  }
}

bool decode_one(std::string_view input, std::size_t& index, std::uint32_t& cp) {
  const auto first = static_cast<unsigned char>(input[index]);
  std::size_t length = 0;
  if (first <= 0x7fU) {
    cp = first;
    ++index;
    return true;
  }
  if (first >= 0xc2U && first <= 0xdfU) {
    length = 2;
    cp = static_cast<std::uint32_t>(first & 0x1fU);
  } else if (first >= 0xe0U && first <= 0xefU) {
    length = 3;
    cp = static_cast<std::uint32_t>(first & 0x0fU);
  } else if (first >= 0xf0U && first <= 0xf4U) {
    length = 4;
    cp = static_cast<std::uint32_t>(first & 0x07U);
  } else {
    ++index;
    return false;
  }
  if (input.size() - index < length) return false;
  for (std::size_t offset = 1; offset < length; ++offset) {
    const auto next = static_cast<unsigned char>(input[index + offset]);
    if ((next & 0xc0U) != 0x80U) {
      ++index;
      return false;
    }
    cp = (cp << 6U) | static_cast<std::uint32_t>(next & 0x3fU);
  }
  if ((length == 3 && ((first == 0xe0U && static_cast<unsigned char>(input[index + 1]) < 0xa0U) ||
                       (first == 0xedU && static_cast<unsigned char>(input[index + 1]) >= 0xa0U))) ||
      (length == 4 && ((first == 0xf0U && static_cast<unsigned char>(input[index + 1]) < 0x90U) ||
                       (first == 0xf4U && static_cast<unsigned char>(input[index + 1]) >= 0x90U))) ||
      cp > 0x10ffffU || (cp >= 0xd800U && cp <= 0xdfffU)) {
    ++index;
    return false;
  }
  index += length;
  return true;
}

class Parser {
 public:
  Parser(std::string_view input, std::size_t max_bytes, JsonNumbers numbers)
      : input_(input), max_bytes_(max_bytes), numbers_(numbers) {}

  JsonParseResult parse() {
    if (input_.size() > max_bytes_) return fail("JSON exceeds byte limit");
    if (!is_valid_utf8(input_)) return fail("JSON is not valid UTF-8");
    skip_space();
    Json value{nullptr};
    if (!parse_value(value, 0)) return fail(error_);
    skip_space();
    if (position_ != input_.size()) return fail("trailing JSON data");
    return {true, std::move(value), {}};
  }

 private:
  JsonParseResult fail(std::string message) const {
    return {false, Json{nullptr}, std::move(message)};
  }

  void skip_space() {
    while (position_ < input_.size()) {
      const char ch = input_[position_];
      if (ch != ' ' && ch != '\t' && ch != '\r' && ch != '\n') break;
      ++position_;
    }
  }

  bool take(char ch) {
    if (position_ >= input_.size() || input_[position_] != ch) return false;
    ++position_;
    return true;
  }

  bool parse_value(Json& out, std::size_t depth) {
    if (depth > 64 || ++nodes_ > 16384) {
      error_ = "JSON nesting or node limit exceeded";
      return false;
    }
    skip_space();
    if (position_ >= input_.size()) {
      error_ = "unexpected end of JSON";
      return false;
    }
    switch (input_[position_]) {
      case 'n': return literal("null", Json{nullptr}, out);
      case 't': return literal("true", Json{true}, out);
      case 'f': return literal("false", Json{false}, out);
      case '"': {
        std::string value;
        if (!parse_string(value)) return false;
        out = Json{std::move(value)};
        return true;
      }
      case '[': return parse_array(out, depth + 1);
      case '{': return parse_object(out, depth + 1);
      default: return parse_number(out);
    }
  }

  bool literal(std::string_view token, Json value, Json& out) {
    if (input_.substr(position_, token.size()) != token) {
      error_ = "invalid JSON literal";
      return false;
    }
    position_ += token.size();
    out = std::move(value);
    return true;
  }

  // Validates the RFC 8259 number grammar first, then decides how to store it.
  // Integer tokens that fit in int64 stay integers. Fractional, exponent and
  // out-of-range integer tokens keep their exact source spelling in
  // JsonNumber when the caller allows legal-number tokens, so no rounding,
  // truncation or string coercion happens. Malformed numbers stay syntax
  // errors in both modes.
  bool parse_number(Json& out) {
    const std::size_t start = position_;
    if (take('-') && position_ >= input_.size()) {
      error_ = "incomplete JSON number";
      return false;
    }
    if (take('0')) {
      if (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') {
        error_ = "leading zero in JSON number";
        return false;
      }
    } else {
      const std::size_t digits = position_;
      while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') ++position_;
      if (digits == position_) {
        error_ = "unsupported JSON number";
        return false;
      }
    }
    if (take('.')) {
      const auto digits = position_;
      while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') ++position_;
      if (digits == position_) { error_ = "incomplete JSON fraction"; return false; }
    }
    if (position_ < input_.size() && (input_[position_] == 'e' || input_[position_] == 'E')) {
      ++position_;
      if (position_ < input_.size() && (input_[position_] == '+' || input_[position_] == '-')) ++position_;
      const auto digits = position_;
      while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') ++position_;
      if (digits == position_) { error_ = "incomplete JSON exponent"; return false; }
    }
    std::int64_t value = 0;
    const auto parsed = std::from_chars(input_.data() + start, input_.data() + position_, value);
    if (parsed.ec == std::errc{} && parsed.ptr == input_.data() + position_) {
      out = Json{value};
      return true;
    }
    if (numbers_ != JsonNumbers::Any) { error_ = "unsupported JSON number"; return false; }
    out = Json{JsonNumber{std::string(input_.substr(start, position_ - start))}};
    return true;
  }

  bool hex4(std::uint32_t& value) {
    if (input_.size() - position_ < 4) return false;
    value = 0;
    for (int index = 0; index < 4; ++index) {
      const char ch = input_[position_++];
      value <<= 4U;
      if (ch >= '0' && ch <= '9') value |= static_cast<std::uint32_t>(ch - '0');
      else if (ch >= 'a' && ch <= 'f') value |= static_cast<std::uint32_t>(ch - 'a' + 10);
      else if (ch >= 'A' && ch <= 'F') value |= static_cast<std::uint32_t>(ch - 'A' + 10);
      else return false;
    }
    return true;
  }

  bool parse_string(std::string& out) {
    if (!take('"')) return false;
    while (position_ < input_.size()) {
      const unsigned char ch = static_cast<unsigned char>(input_[position_++]);
      if (ch == '"') return true;
      if (ch < 0x20U) {
        error_ = "control byte in JSON string";
        return false;
      }
      if (ch != '\\') {
        out.push_back(static_cast<char>(ch));
        continue;
      }
      if (position_ >= input_.size()) {
        error_ = "incomplete JSON escape";
        return false;
      }
      const char escaped = input_[position_++];
      switch (escaped) {
        case '"': out.push_back('"'); break;
        case '\\': out.push_back('\\'); break;
        case '/': out.push_back('/'); break;
        case 'b': out.push_back('\b'); break;
        case 'f': out.push_back('\f'); break;
        case 'n': out.push_back('\n'); break;
        case 'r': out.push_back('\r'); break;
        case 't': out.push_back('\t'); break;
        case 'u': {
          std::uint32_t first = 0;
          if (!hex4(first)) {
            error_ = "invalid JSON unicode escape";
            return false;
          }
          std::uint32_t cp = first;
          if (first >= 0xd800U && first <= 0xdbffU) {
            if (input_.size() - position_ < 6 || input_[position_] != '\\' || input_[position_ + 1] != 'u') {
              error_ = "unpaired JSON high surrogate";
              return false;
            }
            position_ += 2;
            std::uint32_t second = 0;
            if (!hex4(second) || second < 0xdc00U || second > 0xdfffU) {
              error_ = "invalid JSON surrogate pair";
              return false;
            }
            cp = 0x10000U + ((first - 0xd800U) << 10U) + (second - 0xdc00U);
          } else if (first >= 0xdc00U && first <= 0xdfffU) {
            error_ = "unpaired JSON low surrogate";
            return false;
          }
          // An escaped NUL stays in the decoded string. The request envelope
          // accepts it at syntax level; correlation fields reject it, while
          // semantic entry/argv fields report bad_request after `accepted`.
          append_utf8(out, cp);
          break;
        }
        default:
          error_ = "invalid JSON escape";
          return false;
      }
      if (out.size() > max_bytes_) {
        error_ = "decoded JSON string exceeds byte limit";
        return false;
      }
    }
    error_ = "unterminated JSON string";
    return false;
  }

  bool parse_array(Json& out, std::size_t depth) {
    ++position_;
    Json::Array result;
    skip_space();
    if (take(']')) {
      out = Json{std::move(result)};
      return true;
    }
    while (true) {
      Json item{nullptr};
      if (!parse_value(item, depth)) return false;
      result.push_back(std::move(item));
      skip_space();
      if (take(']')) break;
      if (!take(',')) {
        error_ = "expected comma in JSON array";
        return false;
      }
    }
    out = Json{std::move(result)};
    return true;
  }

  bool parse_object(Json& out, std::size_t depth) {
    ++position_;
    Json::Object result;
    skip_space();
    if (take('}')) {
      out = Json{std::move(result)};
      return true;
    }
    while (true) {
      skip_space();
      std::string key;
      if (!parse_string(key)) {
        if (error_.empty()) error_ = "expected object key";
        return false;
      }
      skip_space();
      if (!take(':')) {
        error_ = "expected colon in JSON object";
        return false;
      }
      Json value{nullptr};
      if (!parse_value(value, depth)) return false;
      if (!result.emplace(std::move(key), std::move(value)).second) {
        error_ = "duplicate JSON object key";
        return false;
      }
      skip_space();
      if (take('}')) break;
      if (!take(',')) {
        error_ = "expected comma in JSON object";
        return false;
      }
    }
    out = Json{std::move(result)};
    return true;
  }

  std::string_view input_;
  std::size_t max_bytes_;
  JsonNumbers numbers_;
  std::size_t position_ = 0;
  std::size_t nodes_ = 0;
  std::string error_;
};

}  // namespace

JsonParseResult parse_json(std::string_view input, std::size_t max_bytes, JsonNumbers numbers) {
  return Parser(input, max_bytes, numbers).parse();
}

bool is_valid_utf8(std::string_view value) {
  std::size_t index = 0;
  while (index < value.size()) {
    const std::size_t before = index;
    std::uint32_t cp = 0;
    if (!decode_one(value, index, cp)) return false;
    if (index <= before) return false;
  }
  return true;
}

bool is_session_id(std::string_view value) {
  if (value.size() != 32) return false;
  for (const char ch : value) {
    if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
  }
  return true;
}

std::string json_quote(std::string_view value) {
  static constexpr char hex[] = "0123456789abcdef";
  std::string out;
  out.reserve(value.size() + 2);
  out.push_back('"');
  for (const char raw : value) {
    const auto ch = static_cast<unsigned char>(raw);
    switch (ch) {
      case '"': out += "\\\""; break;
      case '\\': out += "\\\\"; break;
      case '\b': out += "\\b"; break;
      case '\f': out += "\\f"; break;
      case '\n': out += "\\n"; break;
      case '\r': out += "\\r"; break;
      case '\t': out += "\\t"; break;
      default:
        if (ch < 0x20U) {
          out += "\\u00";
          out.push_back(hex[(ch >> 4U) & 0x0fU]);
          out.push_back(hex[ch & 0x0fU]);
        } else {
          out.push_back(static_cast<char>(ch));
        }
    }
  }
  out.push_back('"');
  return out;
}

std::string json_stringify(const Json& value) {
  if (const auto* number = std::get_if<JsonNumber>(&value.value)) return number->token;
  if (std::holds_alternative<std::nullptr_t>(value.value)) return "null";
  if (const auto* boolean = std::get_if<bool>(&value.value)) return *boolean ? "true" : "false";
  if (const auto* integer = std::get_if<std::int64_t>(&value.value)) return std::to_string(*integer);
  if (const auto* string = value.string()) return json_quote(*string);
  if (const auto* array = value.array()) {
    std::string out = "[";
    bool first = true;
    for (const auto& item : *array) {
      if (!first) out.push_back(',');
      first = false;
      out += json_stringify(item);
    }
    out.push_back(']');
    return out;
  }
  std::string out = "{";
  bool first = true;
  for (const auto& [key, item] : *value.object()) {
    if (!first) out.push_back(',');
    first = false;
    out += json_quote(key);
    out.push_back(':');
    out += json_stringify(item);
  }
  out.push_back('}');
  return out;
}

}  // namespace qfli::toolchain
