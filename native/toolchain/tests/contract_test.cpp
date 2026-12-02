#include "qfli_toolchain/internal.hpp"
#include <cstdlib>
#include <iostream>
#include <fcntl.h>

namespace {
using namespace qfli::toolchain;
void require(bool condition, const char* label) {
  if (!condition) { std::cerr << "FAIL: " << label << '\n'; std::exit(1); }
}
std::string request() {
  return R"({"protocol":"qfli-toolchain/1","sessionId":"0123456789abcdef0123456789abcdef","action":"run","language":"dart","projectRoot":"/tmp/project","entry":"main.dart","outputDir":"/tmp/session/output","assetsRoot":"/tmp/assets","timeoutMs":1000,"stdinPresent":false,"argv":[],"lease":{"packageName":"com.azurekiln.qfli.dart.toolchain","longVersionCode":"1","abi":"x86_64","manifestSha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"}})";
}
std::string replace(std::string value, const std::string& from, const std::string& to) {
  const auto position = value.find(from);
  require(position != std::string::npos, "fixture replacement exists");
  value.replace(position, from.size(), to);
  return value;
}
}  // namespace
int main() {
  using namespace qfli::toolchain;
  const auto valid = parse_action_request(request());
  require(valid.ok && valid.correlated, "valid request");
  require(!valid.request.stdin_present, "explicit false stdin");
  require(valid.request.lease.long_version_code == "1", "version remains string");
  require(!parse_action_request(replace(request(), "\"protocol\":", "\"extra\":0,\"protocol\":")).correlated,
          "closed envelope before correlation");
  require(!parse_action_request(replace(request(), "\"longVersionCode\":\"1\"", "\"longVersionCode\":1")).correlated,
          "numeric version rejected");
  require(!parse_action_request(replace(request(), "\"longVersionCode\":\"1\"", "\"longVersionCode\":\"01\"")).correlated,
          "noncanonical version rejected");
  require(!parse_action_request(replace(request(), "\"abi\":", "\"unknown\":true,\"abi\":")).correlated,
          "closed lease");
  const auto unsupported = parse_action_request(replace(request(), "\"run\"", "\"query\""));
  require(unsupported.correlated && !unsupported.ok && unsupported.error == "unsupported_action",
          "semantic action rejection is correlated");
  const auto language = parse_action_request(replace(request(), "\"language\":\"dart\"", "\"language\":\"go\""));
  require(language.correlated && language.error == "unsupported_language", "language rejection");
  const auto absent = parse_action_request(replace(request(), "\"stdinPresent\":false,", ""));
  require(absent.correlated && !absent.ok, "stdin boolean mandatory");
  require(!parse_action_request(replace(request(), "\"stdinPresent\":false", "\"stdinPresent\":0")).ok,
          "stdin is not integer");
  require(parse_action_request(replace(request(), "\"stdinPresent\":false", "\"stdinPresent\":true")).ok,
          "explicit true stdin");
  require(!parse_action_request(replace(replace(request(), "\"run\"", "\"compile\""),
          "\"stdinPresent\":false", "\"stdinPresent\":true")).ok, "compile no stdin");
  require(!parse_action_request(replace(request(), "\"argv\":[]", "\"argv\":[1]")).ok, "argv strings");
  require(!parse_json("{\"x\":1,\"x\":2}", 100).ok, "duplicate keys");
  require(!parse_json("{\"x\":1.0}", 100).ok, "strict default rejects floats");
  const auto number = parse_json("1.0e+300", 100, JsonNumbers::Any);
  require(number.ok && number.value.integer() == nullptr &&
          json_stringify(number.value) == "1.0e+300", "request number token without float conversion");
  require(!parse_json("1.e2", 100, JsonNumbers::Any).ok, "invalid fraction remains syntax error");
  require(!parse_json("\"\\u0000\"", 100).ok, "no escaped NUL");
  require(!parse_json("\"\\ud800\"", 100).ok, "no unpaired surrogate");
  require(parse_json("\"\\ud83d\\ude00\"", 100).ok, "surrogate pair");
  require(!parse_json(std::string("\"") + static_cast<char>(0xff) + "\"", 100).ok, "strict UTF8");
  require(!parse_json(std::string(kMaxRequestBytes + 1, ' '), kMaxRequestBytes).ok, "request bound");
  require(json_quote("a\n\"\\") == "\"a\\n\\\"\\\\\"", "JSON escaping");
  const auto run = build_run_arguments("/p/main.dart", "/p/.dart_tool/package_config.json");
  require(run == std::vector<std::string>{"--disable-dart-dev", "--packages=/p/.dart_tool/package_config.json",
          "/p/main.dart"}, "raw VM run arguments");
  const auto compile = build_kernel_arguments("/p/main.dart", "/o/program.dill", "");
  require(compile == std::vector<std::string>{"--disable-dart-dev", "--snapshot-kind=kernel",
          "--snapshot=/o/program.dill", "/p/main.dart"}, "raw VM compile arguments");
  require(relative_path("lib/main.dart"), "relative entry");
  require(!relative_path("../main.dart") && !relative_path("/main.dart") &&
          !relative_path("a//b") && !relative_path("a/./b") && !relative_path("a\\b"), "unsafe paths");
  Utf8Decoder decoder;
  require(decoder.push("\xf0\x9f").empty(), "pending multibyte");
  require(decoder.push("\x98\x80") == "\xf0\x9f\x98\x80", "split multibyte");
  require(decoder.push("\xe2\x82").empty(), "pending trailing sequence");
  require(decoder.push({}, true) == "\xef\xbf\xbd", "EOF replacement");
  Utf8Decoder invalid;
  require(invalid.push("\xe2x") == "\xef\xbf\xbdx", "invalid continuation");
  Fd sink(::open("/dev/null", O_WRONLY | O_CLOEXEC));
  require(static_cast<bool>(sink), "event sink");
  EventWriter writer("0123456789abcdef0123456789abcdef", 4, sink.get());
  require(writer.accepted(valid.request.lease), "event accepted");
  require(writer.text("stdout", "a"), "last ordinary text event");
  Utf8Decoder eof_decoder;
  require(eof_decoder.push("\xe2").empty(), "pending EOF replacement");
  require(!writer.text("stdout", eof_decoder.push({}, true)) && writer.limit(),
          "EOF decoder flush latches event limit");
  require(writer.terminal(2, "output_limit", "limit"), "terminal survives reserved event budget");
  std::cout << "native parser, UTF8, path and VM argv contracts passed\n";
  return 0;
}
