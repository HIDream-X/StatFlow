cmake_minimum_required(VERSION 3.16)
project(StatFlow VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

# csv-parser v5.10.1 (same pinned source as CsvBench third_party)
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
    message(FATAL_ERROR "Missing third_party/csv-parser (v5.10.1). Put the pinned csv-parser source there.")
endif()
add_subdirectory("${CSV_PARSER_DIR}" "${CMAKE_BINARY_DIR}/csv-parser-build")

add_executable(StatFlowCli
    src/main.cpp
    src/ops.h
    src/op_common.cpp
    src/op_preview.cpp
    src/op_list_engines.cpp
    src/op_trial.cpp
    src/op_read_records.cpp
    src/op_analyze.cpp
    src/op_export.cpp
    src/op_recommend.cpp
    src/dict.cpp
    src/analysis.cpp
    src/stats_math.cpp
    src/events.cpp
    src/engines.cpp
    src/records.h
    src/strict_csv.cpp
    src/reader_native.cpp
    src/reader_csvparser.cpp
    src/childpipe.cpp
    src/reader_python.cpp
    src/support/json.cpp
    src/support/sha256.cpp
    src/support/pathutil.cpp
    src/support/util.cpp
)
target_include_directories(StatFlowCli PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(StatFlowCli PRIVATE csv psapi shell32)
target_compile_definitions(StatFlowCli PRIVATE
    STATFLOW_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}"
    STATFLOW_CMAKE_VERSION="${CMAKE_VERSION}"
    STATFLOW_BUILD_TYPE="${CMAKE_BUILD_TYPE}"
)
if(MINGW)
    target_link_options(StatFlowCli PRIVATE -static)
endif()

add_custom_command(TARGET StatFlowCli POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/python/statflow_worker.py"
        "$<TARGET_FILE_DIR:StatFlowCli>/statflow_worker.py"
    COMMENT "Copy statflow_worker.py next to StatFlowCli.exe"
)
