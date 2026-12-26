#pragma once
#include <memory>
#include <string>
#include <vector>
#include "records.h"

namespace statflow {

struct EngineCaps {
    bool quoted_fields = false;
    bool embedded_newline = false;
    bool embedded_comma_in_quotes = false;
    bool utf8_bom = false;
    bool preserves_raw_text = true;
};

struct EngineInfo {
    std::string engine_id;
    std::string name;
    std::string default_config_id;
    std::string mode;
    EngineCaps caps;
    std::vector<std::string> declared_unsupported;
};

const std::vector<EngineInfo>& engine_infos();
const EngineInfo* find_engine_info(const std::string& engine_id);

struct ResolvedConfig {
    std::string engine_id;
    std::string config_id;
    std::string mode;
    int threads = 0;             // C: requested parser worker threads
    long long chunk_size = 0;    // C: fixed chunk/buffer bytes (bulk fixed total buffer config)
    int chunk_rows = 0;          // F: pandas chunksize
    std::string profile = "v2";  // E/F product profile (v2 only; legacy v1 rejected)
};

// Resolves engine + optional --config-id into a product config. On error fills issue (exit code 2 family).
bool resolve_engine_config(const std::string& engine_id, const std::string& requested_config_id,
                           ResolvedConfig& out, ReadIssue& issue);

std::string resolve_python_executable();
std::string resolve_worker_script();
bool python_executable_available();

std::unique_ptr<ICsvRecordReader> create_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                ReadIssue& issue);
std::unique_ptr<ICsvRecordReader> make_native_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                     ReadIssue& issue);
std::unique_ptr<ICsvRecordReader> make_csvparser_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                        ReadIssue& issue);
std::unique_ptr<ICsvRecordReader> make_python_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                     ReadIssue& issue);

// Availability of an engine for a given input file.
struct EngineAvailability {
    bool available = true;
    std::string status = "available";  // available | unsupported | missing_dependency
    std::string reason_code;           // e.g. E_ENGINE_UNSUPPORTED
    std::string reason;
    bool has_record = false;
    std::string first_offending_record_id;
    bool has_column = false;
    std::string first_offending_column_id;
};

EngineAvailability check_engine_availability(const std::string& engine_id, const std::string& input_path);

// Shared builder for the frozen A-unsupported error (trial / read-records / preview-level errors).
ReadIssue make_engine_unsupported_issue(const std::string& engine_id, bool has_record, const std::string& record_id,
                                        bool has_column, const std::string& column_id, const std::string& reason);

} // namespace statflow
