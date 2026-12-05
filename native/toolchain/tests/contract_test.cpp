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
std::string package_request_json(const std::string& package_json) {
  return replace(request(), "\"packageName\":\"com.azurekiln.qfli.dart.toolchain\"",
      "\"packageName\":" + package_json);
}
std::string package_request(const std::string& package) {
  return package_request_json(json_quote(package));
}
std::string unicode_spelling(std::string_view value) {
  constexpr char digits[] = "0123456789abcdef";
  std::string result = "\"";
  for (const char raw : value) {
    const auto byte = static_cast<unsigned char>(raw);
    result += "\\u00";
    result += digits[byte >> 4U];
    result += digits[byte & 0xfU];
  }
  return result + '"';
}
void package_contracts() {
  const auto baseline = parse_action_request(request());
  const auto baseline_lease = lease_json(baseline.request.lease);
  for (const auto& package : {"a.b", "A.B0_", "com.Example_tool.V2", "a.class",
                            "com.azurekiln.qfli.cpp.toolchain",
                            "com.azurekiln.qfli.dart.toolchain",
                            "com.azurekiln.qfli.go.toolchain",
                            "com.azurekiln.qfli.java.toolchain",
                            "com.azurekiln.qfli.json.toolchain",
                            "com.azurekiln.qfli.script.toolchain",
                            "com.azurekiln.qfli.note.toolchain",
                            "com.azurekiln.qfli.pyflow.toolchain",
                            "com.azurekiln.qfli.rust.toolchain",
                            "com.azurekiln.qfli.sql.toolchain",
                            "com.azurekiln.qfli.web.toolchain",
                            "outside.Catalog"}) {
    const auto parsed = parse_action_request(package_request(package));
    require(parsed.correlated && parsed.ok && parsed.request.lease.package_name == package,
            "ASCII dotted package grammar accepts and preserves exact identity");
    require(lease_json(parsed.request.lease) == replace(baseline_lease,
        json_quote(baseline.request.lease.package_name), json_quote(package)),
        "lease serialization echoes the exact package and other lease fields");
  }
  for (const std::size_t size : {3U, 201U, 222U, 223U}) {
    const std::string package = "a." + std::string(size - 2, 'a');
    require(package.size() == size, "boundary package decoded byte length");
    const auto literal = parse_action_request(package_request(package));
    const auto escaped = parse_action_request(package_request_json(unicode_spelling(package)));
    require(literal.correlated && literal.ok && literal.request.lease.package_name == package,
            "3, 201, 222 and 223-byte package names pass the lease boundary");
    require(escaped.correlated && escaped.ok && escaped.request.lease.package_name == package &&
            lease_json(escaped.request.lease) == lease_json(literal.request.lease),
            "all-Unicode-escaped spelling counts decoded bytes and preserves lease identity");
  }
  for (const std::size_t size : {224U, 256U}) {
    const std::string package = "a." + std::string(size - 2, 'a');
    const auto literal = parse_action_request(package_request(package));
    const auto escaped = parse_action_request(package_request_json(unicode_spelling(package)));
    require(!literal.correlated && !literal.ok && !escaped.correlated && !escaped.ok,
            "224 and 256 decoded package bytes reject before correlation without truncation");
  }
  for (const auto& package : {"", "a", "ab", "android", ".a", "a.", "a..b", ".", "..",
                            "1a.b", "_a.b", "a.1b", "a._b", "a.$b",
                            "a.b-c", "a.b+c", "a/b", "a\\b", "a:b", "a.\"b",
                            "a.%62", "a.b.", "a..b.c", "a.b c"}) {
    const auto parsed = parse_action_request(package_request(package));
    require(!parsed.correlated && !parsed.ok,
            "invalid package segment or punctuation rejects before correlation");
  }
  for (unsigned int byte = 0; byte <= 0x7fU; ++byte) {
    if (byte > 0x20U && byte != 0x7fU) continue;
    const std::string control(1, static_cast<char>(byte));
    for (const auto& package : {control + "a.b", "a." + control + "b", "a.b" + control}) {
      const auto parsed = parse_action_request(package_request(package));
      require(!parsed.correlated && !parsed.ok,
              "all ASCII controls, spaces and DEL reject at every package position");
    }
  }
  for (const auto& spelling : {R"("a.b\r\n")", R"("a.\u0000b")", R"("a.\u0020b")",
                              R"("a.\u0009b")", R"("a.b\u000d")", R"("a.b\u000a")",
                              R"("a\u002fb")", R"("a\u005cb")"}) {
    const auto parsed = parse_action_request(package_request_json(spelling));
    require(!parsed.correlated && !parsed.ok,
            "JSON escapes cannot bypass the complete decoded package grammar");
  }
  for (const auto& package : {"\xc3\xa9.b", "a.\xe4\xb8\xad", "\xef\xbc\xa1.b",
                            "a\xef\xbc\x8e" "b", "a.\xe2\x80\xa8", "a.\xe2\x80\xa9",
                            "a.\xf0\x9f\x98\x80"}) {
    const auto parsed = parse_action_request(package_request(package));
    require(!parsed.correlated && !parsed.ok, "non-ASCII package bytes reject before correlation");
  }
  for (const auto& spelling : {R"("\u00e9.b")", R"("a.\u4e2d")", R"("\uff21.b")",
                              R"("a\uff0eb")", R"("a.\u2028")", R"("a.\u2029")",
                              R"("a.\ud83d\ude00")"}) {
    const auto parsed = parse_action_request(package_request_json(spelling));
    require(!parsed.correlated && !parsed.ok, "escaped Unicode remains outside package grammar");
  }
  for (const auto& spelling : {"null", "1", "true", "[]", "{}"}) {
    const auto parsed = parse_action_request(package_request_json(spelling));
    require(!parsed.correlated && !parsed.ok, "packageName must be a JSON string");
  }
  const auto missing = parse_action_request(replace(request(),
      "\"packageName\":\"com.azurekiln.qfli.dart.toolchain\",", ""));
  require(!missing.correlated && !missing.ok, "missing packageName rejects before correlation");
  for (const auto& duplicate_key : {R"("packageName")", R"("\u0070ackageName")"}) {
    const auto duplicate = parse_action_request(replace(request(), "\"packageName\":",
        std::string(duplicate_key) + ":\"a.b\",\"packageName\":"));
    require(!duplicate.correlated && !duplicate.ok,
            "duplicate decoded packageName keys reject before correlation");
  }
  const auto lower = parse_action_request(package_request("a.b"));
  const auto upper = parse_action_request(package_request("a.B"));
  const auto escaped = parse_action_request(package_request_json(R"("\u0061\u002eb")"));
  require(lower.correlated && lower.ok && upper.correlated && upper.ok &&
          lower.request.lease.package_name != upper.request.lease.package_name,
          "package case variants remain distinct identities");
  require(escaped.correlated && escaped.ok &&
          lease_json(escaped.request.lease) == lease_json(lower.request.lease),
          "equivalent literal and escaped package spelling echo the identical decoded lease");
  const std::string other_package = "com.azurekiln.qfli.sql.toolchain";
  const auto other_request = package_request(other_package);
  const auto action = parse_action_request(replace(other_request, "\"run\"", "\"query\""));
  require(action.correlated && !action.ok && action.error == "unsupported_action" &&
          action.request.lease.package_name == other_package,
          "valid different lease preserves later unsupported_action semantics");
  const auto language = parse_action_request(replace(other_request,
      "\"language\":\"dart\"", "\"language\":\"sql\""));
  require(language.correlated && !language.ok && language.error == "unsupported_language" &&
          language.request.lease.package_name == other_package,
          "valid different lease preserves later unsupported_language semantics");
  const auto entry = parse_action_request(replace(other_request,
      "\"entry\":\"main.dart\"", "\"entry\":\"../main.dart\""));
  require(entry.correlated && !entry.ok && entry.error == "bad_request" &&
          entry.request.lease.package_name == other_package,
          "valid different lease preserves later path bad_request semantics");
}
}  // namespace
int main() {
  using namespace qfli::toolchain;
  const auto valid = parse_action_request(request());
  require(valid.ok && valid.correlated, "valid request");
  package_contracts();
  require(!valid.request.stdin_present, "explicit false stdin");
  require(valid.request.lease.long_version_code == "1", "version remains string");
  const auto max_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"9223372036854775807\""));
  require(max_version.correlated && max_version.ok, "int64 maximum version accepted");
  const auto max_version_plus_one = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"9223372036854775808\""));
  require(!max_version_plus_one.correlated, "int64 overflow version rejected before correlation");
  const auto twenty_digits = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"10000000000000000000\""));
  require(!twenty_digits.correlated, "20-digit version rejected before correlation");
  const auto zero_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"0\""));
  require(!zero_version.correlated, "zero version rejected before correlation");
  const auto empty_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"\""));
  require(!empty_version.correlated, "empty version rejected before correlation");
  const auto spaced_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\" 1\""));
  require(!spaced_version.correlated, "whitespace version rejected before correlation");
  const auto fractional_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"1.0\""));
  require(!fractional_version.correlated, "decimal version string rejected before correlation");
  const auto exponent_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"1e3\""));
  require(!exponent_version.correlated, "exponent version string rejected before correlation");
  const auto signed_version = parse_action_request(replace(request(), "\"longVersionCode\":\"1\"",
      "\"longVersionCode\":\"-1\""));
  require(!signed_version.correlated, "signed version rejected before correlation");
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
  for (const auto& numeric : {"1000.5", "1000.0", "1e3"}) {
    const auto timeout = parse_action_request(replace(request(), "\"timeoutMs\":1000",
        std::string("\"timeoutMs\":") + numeric));
    require(timeout.correlated && !timeout.ok && timeout.error == "bad_request",
            "fractional/exponent timeout is semantic bad_request after accepted");
  }
  const auto missing_timeout = parse_action_request(replace(request(), "\"timeoutMs\":1000,", ""));
  require(missing_timeout.correlated && !missing_timeout.ok && missing_timeout.error == "bad_request",
          "missing timeout is semantic bad_request after accepted");
  const auto huge_timeout = parse_action_request(replace(request(), "\"timeoutMs\":1000",
      "\"timeoutMs\":123456789012345678901234567890"));
  require(huge_timeout.correlated && huge_timeout.error == "bad_request",
          "out-of-range integer timeout is semantic bad_request after accepted");
  for (const auto& field : {"action", "language", "entry", "stdinPresent", "argv"}) {
    const std::string key = std::string("\"") + field + "\":";
    const auto position = request().find(key);
    require(position != std::string::npos, "missing-field fixture exists");
    auto without = request();
    const auto end = without.find(',', position);
    require(end != std::string::npos, "missing-field fixture ends");
    without.erase(position, end + 1 - position);
    const auto missing = parse_action_request(without);
    require(missing.correlated && !missing.ok && missing.error == "bad_request",
            "missing semantic field stays correlated bad_request");
  }
  const auto nul_entry = parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
      "\"entry\":\"ma\\u0000in.dart\""));
  require(nul_entry.correlated && !nul_entry.ok && nul_entry.error == "bad_request",
          "escaped NUL entry is semantic bad_request after accepted");
  const auto nul_argv = parse_action_request(replace(request(), "\"argv\":[]",
      "\"argv\":[\"a\\u0000b\"]"));
  require(nul_argv.correlated && !nul_argv.ok && nul_argv.error == "bad_request",
          "escaped NUL argv is semantic bad_request after accepted");
  const auto nul_protocol = parse_action_request(replace(request(), "\"protocol\":\"qfli-toolchain/1\"",
      "\"protocol\":\"qfli\\u0000toolchain/1\""));
  require(!nul_protocol.correlated, "NUL in a correlation field rejects before accepted");
  const auto nul_session = parse_action_request(replace(request(),
      "\"sessionId\":\"0123456789abcdef0123456789abcdef\"",
      "\"sessionId\":\"0123456789abcdef0123456789abcde\\u0000\""));
  require(!nul_session.correlated, "NUL in sessionId rejects before correlation");
  const auto nul_lease = parse_action_request(replace(request(), "\"manifestSha256\":\"0123",
      "\"manifestSha256\":\"012\\u0000"));
  require(!nul_lease.correlated, "NUL inside a lease digest rejects before correlation");
  const auto nul_lease_key = parse_action_request(replace(request(), "\"abi\":",
      "\"a\\u0000bi\":\"x86_64\",\"abi\":"));
  require(!nul_lease_key.correlated, "NUL lease key is an unknown key and rejects before correlation");
  require(!parse_json("{\"x\":1,\"x\":2}", 100).ok, "duplicate keys");
  require(!parse_json("{\"x\":1.0}", 100).ok, "strict default rejects floats");
  const auto number = parse_json("1.0e+300", 100, JsonNumbers::Any);
  require(number.ok && number.value.integer() == nullptr &&
          json_stringify(number.value) == "1.0e+300", "request number token without float conversion");
  for (const auto& token : {"1000.0", "1000.5", "1e3", "1E+3", "1e-3", "0.1", "-0.0",
                            "9223372036854775808", "-9223372036854775809",
                            "123456789012345678901234567890"}) {
    const auto raw = std::string(token);
    const auto legal = parse_json(raw, 100, JsonNumbers::Any);
    require(legal.ok && legal.value.integer() == nullptr && json_stringify(legal.value) == token,
            "legal number token survives syntax parsing exactly");
    require(!parse_json(raw, 100).ok, "strict mode still rejects non-int64 number tokens");
  }
  require(parse_json("1234567890123456789", 100, JsonNumbers::Any).value.integer() != nullptr,
          "in-range integer stays an integer token");
  for (const auto& malformed : {"01", "1.", ".1", "1.e2", "1e", "1e+", "-", "+1", "00",
                                "NaN", "Infinity", "0x10"}) {
    require(!parse_json(malformed, 100, JsonNumbers::Any).ok,
            "malformed number token remains a syntax error");
  }
  const auto escaped_nul = parse_json("\"a\\u0000b\"", 100, JsonNumbers::Any);
  require(escaped_nul.ok && escaped_nul.value.string() != nullptr &&
          escaped_nul.value.string()->size() == 3 && (*escaped_nul.value.string())[1] == '\0',
          "escaped NUL survives syntax parsing as a decoded byte");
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
  const std::string maximum_entry = std::string(235, 'a') + ".dart";
  require(maximum_entry.size() == 240 &&
          parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
              "\"entry\":\"" + maximum_entry + "\"")).ok, "240-byte entry accepted");
  const std::string oversized_entry = std::string(236, 'a') + ".dart";
  const auto oversized = parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
      "\"entry\":\"" + oversized_entry + "\""));
  require(oversized_entry.size() == 241 && oversized.correlated && !oversized.ok &&
          oversized.error == "bad_request", "241-byte entry is semantic bad_request");
  const auto unicode_entry = parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
      "\"entry\":\"lib/\\u00e9.dart\""));
  require(unicode_entry.correlated && unicode_entry.ok && unicode_entry.request.entry == "lib/\xc3\xa9.dart",
          "UTF-8 entry stays byte-exact");
  require(!parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
      "\"entry\":\"lib\\\\main.dart\"")).ok, "backslash entry rejected");
  require(!parse_action_request(replace(request(), "\"entry\":\"main.dart\"",
      "\"entry\":\"lib/main.dart/\"")).ok, "trailing slash entry rejected");
  const auto relative_project = parse_action_request(replace(request(), "\"projectRoot\":\"/tmp/project\"",
      "\"projectRoot\":\"tmp/project\""));
  require(relative_project.correlated && !relative_project.ok && relative_project.error == "bad_request",
          "relative projectRoot is semantic bad_request after accepted");
  const auto trailing_project = parse_action_request(replace(request(), "\"projectRoot\":\"/tmp/project\"",
      "\"projectRoot\":\"/tmp/project/\""));
  require(trailing_project.correlated && !trailing_project.ok && trailing_project.error == "bad_request",
          "trailing slash projectRoot is semantic bad_request after accepted");
  const auto duplicate_slash_assets = parse_action_request(replace(request(), "\"assetsRoot\":\"/tmp/assets\"",
      "\"assetsRoot\":\"/tmp//assets\""));
  require(duplicate_slash_assets.correlated && !duplicate_slash_assets.ok &&
          duplicate_slash_assets.error == "bad_request",
          "duplicate slash assetsRoot is semantic bad_request after accepted");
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
