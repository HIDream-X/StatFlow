#pragma once
#include <string>
#include <vector>
#include <memory>
#include "support/json.h"
#include "support/util.h"

namespace statflow {

// Engine / parse error carrier shared by all six readers and operations.
struct ReadIssue {
    std::string code;      // e.g. E_ENGINE_UNSUPPORTED, E_COLUMN_COUNT, E_IO_READ, ...
    std::string message;   // human-readable message (Chinese, matches P1 wording where frozen)
    Json details = Json::object();
    int exit_code = 0;     // filled by finalize(); 0 => derive from code
    void finalize() { exit_code = exit_code_for_error(code); }
};

struct ReaderOptions {
    size_t batch_rows = 1000;
    std::string python_exe;     // resolved python executable path/name
    std::string worker_script;  // resolved statflow_worker.py path
};

// C++17 unified questionnaire CSV record reader interface.
// One implementation per engine family (A native, B/C csv-parser, D/E/F Python worker);
// each implementation opens its own real parsing path and returns raw text fields.
class ICsvRecordReader {
public:
    virtual ~ICsvRecordReader() = default;
    virtual std::string engine_id() const = 0;
    virtual std::string config_id() const = 0;
    virtual std::string mode() const = 0;
    virtual std::string implementation_path() const = 0;

    // Opens the input and parses the header row. Returns false and fills issue on failure.
    virtual bool open(const std::string& input_path, std::vector<std::string>& header, ReadIssue& issue) = 0;

    // Reads up to max_rows next logical data records into rows (raw text fields,
    // unescaped exactly like the preview `raw` field). On error returns false and fills issue.
    virtual bool read_batch(size_t max_rows, std::vector<std::vector<std::string>>& rows, bool& eof,
                            ReadIssue& issue) = 0;

    virtual void cancel() {}
    virtual void close() {}

    // Machine-readable call evidence: which real path/process/library config served this read.
    virtual Json call_evidence() const = 0;
};

} // namespace statflow
