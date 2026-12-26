cmake_minimum_required(VERSION 3.16)
project(CsvBench VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

# csv-parser v5.10.1 defaults to C++20 in its own CMake; force C++17 for all targets.
set(CSV_ENABLE_THREADS ON CACHE BOOL "" FORCE)
set(CSV_ENABLE_EXCEPTIONS ON CACHE BOOL "" FORCE)
set(CSV_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
set(CSV_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(CSV_BUILD_BENCHMARK_CHARTS OFF CACHE BOOL "" FORCE)
set(CSV_ENABLE_MODULE OFF CACHE BOOL "" FORCE)

set(CSV_PARSER_DIR "${CMAKE_CURRENT_SOURCE_DIR}/third_party/csv-parser")
if(NOT EXISTS "${CSV_PARSER_DIR}/CMakeLists.txt")
    set(CSV_PARSER_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/csv-parser")
endif()
if(NOT EXISTS "${CSV_PARSER_DIR}/CMakeLists.txt")
    message(FATAL_ERROR "Missing third_party/csv-parser (v5.10.1). See docs/core_guide.md build instructions.")
endif()
add_subdirectory("${CSV_PARSER_DIR}" "${CMAKE_BINARY_DIR}/csv-parser-build")

add_executable(CsvBenchCli
    src/cli/main.cpp
    src/core/Sha256.cpp
    src/core/Json.cpp
    src/core/Model.cpp
    src/core/PathUtil.cpp
    src/core/ProcessRunner.cpp
    src/core/Environment.cpp
    src/core/Batch.cpp
    src/core/Validator.cpp
    src/core/Targets.cpp
)
target_include_directories(CsvBenchCli PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(CsvBenchCli PRIVATE csv psapi shell32 advapi32)
target_compile_definitions(CsvBenchCli PRIVATE
    CSVBENCH_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}"
    CSVBENCH_CMAKE_VERSION="${CMAKE_VERSION}"
    CSVBENCH_BUILD_TYPE="${CMAKE_BUILD_TYPE}"
)
if(MINGW)
    target_link_options(CsvBenchCli PRIVATE -static)
endif()

add_custom_command(TARGET CsvBenchCli POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/src/python_worker.py"
        "$<TARGET_FILE_DIR:CsvBenchCli>/python_worker.py"
    COMMENT "Copy python_worker.py next to CsvBenchCli.exe"
)
