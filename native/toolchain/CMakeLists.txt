cmake_minimum_required(VERSION 3.22)
project(qfli_dart_toolchain LANGUAGES CXX)

option(QFLI_TOOLCHAIN_BUILD_TESTS "Build host-only native contract tests" ON)
if(ANDROID AND NOT ANDROID_STL STREQUAL "c++_static")
    message(FATAL_ERROR "Dart toolchain PIE requires -DANDROID_STL=c++_static")
endif()

add_library(qfli_toolchain_core STATIC
    src/json.cpp
    src/toolchain.cpp
    src/filesystem.cpp
    src/events.cpp
    src/vm.cpp
    src/process.cpp
    src/sha256.cpp
    src/action.cpp
    src/command.cpp
)
target_include_directories(qfli_toolchain_core PUBLIC include)
target_compile_features(qfli_toolchain_core PUBLIC cxx_std_17)
target_compile_definitions(qfli_toolchain_core PRIVATE _GNU_SOURCE)
target_compile_options(qfli_toolchain_core PRIVATE
    -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Werror
)
set_target_properties(qfli_toolchain_core PROPERTIES POSITION_INDEPENDENT_CODE ON)

function(qfli_add_pie target source output_name)
    add_executable(${target} ${source})
    target_link_libraries(${target} PRIVATE qfli_toolchain_core)
    target_compile_features(${target} PRIVATE cxx_std_17)
    target_compile_options(${target} PRIVATE
        -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Werror
    )
    set_target_properties(${target} PROPERTIES
        OUTPUT_NAME "${output_name}"
        PREFIX "lib"
        SUFFIX ".so"
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    )
    if(ANDROID)
        target_compile_options(${target} PRIVATE -fPIE)
        target_link_options(${target} PRIVATE
            -pie
            -Wl,-z,max-page-size=16384
            -Wl,-z,relro
            -Wl,-z,now
            -Wl,--no-undefined
        )
        set(_install_dir "jniLibs/${ANDROID_ABI}")
    else()
        set(_install_dir "bin")
    endif()
    install(TARGETS ${target} RUNTIME DESTINATION "${_install_dir}")
endfunction()

qfli_add_pie(qfli_toolchain src/action_main.cpp qfli_toolchain)
qfli_add_pie(qfli_dart_command src/command_main.cpp qfli_dart_command)

if(QFLI_TOOLCHAIN_BUILD_TESTS AND NOT ANDROID)
    enable_testing()
    add_executable(qfli_toolchain_contract_test tests/contract_test.cpp)
    target_link_libraries(qfli_toolchain_contract_test PRIVATE qfli_toolchain_core)
    target_compile_features(qfli_toolchain_contract_test PRIVATE cxx_std_17)
    target_compile_options(qfli_toolchain_contract_test PRIVATE
        -Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion -Werror
    )
    add_test(NAME qfli_toolchain_contract_test COMMAND qfli_toolchain_contract_test)
endif()
