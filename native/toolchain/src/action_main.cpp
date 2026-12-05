#include "qfli_toolchain/internal.hpp"
#include <unistd.h>

int main(int argc, char** argv) {
  try {
    return qfli::toolchain::run_action(argc, argv);
  } catch (...) {
    static_cast<void>(qfli::toolchain::write_all(STDERR_FILENO, "qfli toolchain: request rejected\n"));
    return 2;
  }
}
