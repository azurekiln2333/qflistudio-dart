#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

namespace qfli::toolchain {

struct JsonNumber { std::string token; };
enum class JsonNumbers { IntegersOnly, Any };

struct Json {
  using Array = std::vector<Json>;
  using Object = std::map<std::string, Json, std::less<>>;
  using Storage = std::variant<std::nullptr_t, bool, std::int64_t, std::string,
                               Array, Object, JsonNumber>;
  Storage value;

  bool is_object() const;
  bool is_array() const;
  bool is_string() const;
  bool is_integer() const;
  const Object* object() const;
  const Array* array() const;
  const std::string* string() const;
  const std::int64_t* integer() const;
  const Json* get(std::string_view key) const;
};

struct JsonParseResult {
  bool ok = false;
  Json value{nullptr};
  std::string error;
};

JsonParseResult parse_json(std::string_view input, std::size_t max_bytes,
                           JsonNumbers numbers = JsonNumbers::IntegersOnly);
std::string json_quote(std::string_view value);
std::string json_stringify(const Json& value);
bool is_valid_utf8(std::string_view value);
bool is_session_id(std::string_view value);

}  // namespace qfli::toolchain
