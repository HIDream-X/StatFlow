#include "engines.h"
#include "support/util.h"
#include "support/pathutil.h"
#include "csv.hpp"
#include <windows.h>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

namespace statflow {
namespace {

// Engines B (sync) and C (parallel, fixed chunk/buffer) backed by vincentlaucsb/csv-parser 5.10.1.
class CsvParserReader : public ICsvRecordReader {
public:
    CsvParserReader(ResolvedConfig cfg) : cfg_(std::move(cfg)) {}

    std::string engine_id() const override { return cfg_.engine_id; }
    std::string config_id() const override { return cfg_.config_id; }
    std::string mode() const override { return cfg_.mode; }
    std::string implementation_path() const override {
        if (cfg_.engine_id == "B") return "csv-parser@5.10.1 sync stream reader (threading=false)";
        return "csv-parser@5.10.1 parallel fixed-chunk stream reader (threading=true)";
    }

    bool open(const std::string& input_path, std::vector<std::string>& header, ReadIssue& issue) override {
        input_ = input_path;
        try {
            stream_ = std::make_unique<std::ifstream>(path_from_utf8(input_path), std::ios::binary);
            if (!*stream_) {
                issue.code = "E_IO_READ";
                issue.message = "输入文件不存在或不可读: " + input_path;
                issue.details = Json::object();
                issue.details.set("input", Json::string(input_path));
                issue.finalize();
                return false;
            }
            csv::CSVFormat fmt;
            fmt.delimiter(',').quote('"').no_header();
            if (cfg_.engine_id == "B") {
                fmt.threading(false);
            } else {
                fmt.threading(true);
                fmt.speculative_parallel_threads(static_cast<size_t>(cfg_.threads > 0 ? cfg_.threads : 2));
                fmt.speculative_parallel_min_bytes(1);
                if (cfg_.chunk_size > 0) fmt.chunk_size(static_cast<size_t>(cfg_.chunk_size));
            }
            reader_ = std::make_unique<csv::CSVReader>(*stream_, fmt);
            csv::CSVRow row;
            if (!reader_->read_row(row)) {
                std::error_code ec;
                auto sz = std::filesystem::file_size(path_from_utf8(input_path), ec);
                issue.code = "E_EMPTY_INPUT";
                issue.message = "输入为空文件（无表头）";
                issue.details = Json::object();
                issue.details.set("size_bytes", Json::integer(ec ? 0 : static_cast<long long>(sz)));
                issue.finalize();
                return false;
            }
            header_.clear();
            header_.reserve(row.size());
            for (size_t i = 0; i < row.size(); ++i) header_.push_back(row[i].get<std::string>());
            if (header_.empty()) {
                issue.code = "E_EMPTY_INPUT";
                issue.message = "输入为空文件（无表头）";
                issue.details = Json::object();
                issue.details.set("size_bytes", Json::integer(0));
                issue.finalize();
                return false;
            }
            header = header_;
            lib_parse_worker_count_ = static_cast<long long>(reader_->parse_worker_count());
            lib_chunk_size_ = static_cast<long long>(reader_->get_format().get_chunk_size());
            lib_threading_enabled_ = reader_->get_format().is_threading_enabled();
            return true;
        } catch (const std::exception& e) {
            issue.code = "E_INTERNAL";
            issue.message = std::string("csv-parser open error: ") + e.what();
            issue.details = Json::object();
            issue.finalize();
            return false;
        } catch (...) {
            issue.code = "E_INTERNAL";
            issue.message = "csv-parser open error (unknown)";
            issue.details = Json::object();
            issue.finalize();
            return false;
        }
    }

    bool read_batch(size_t max_rows, std::vector<std::vector<std::string>>& rows, bool& eof,
                    ReadIssue& issue) override {
        rows.clear();
        eof = false;
        try {
            while (rows.size() < max_rows) {
                if (g_cancel_flag) {
                    issue.code = "E_CANCELLED";
                    issue.message = "已取消";
                    issue.details = Json::object();
                    issue.finalize();
                    return false;
                }
                csv::CSVRow row;
                if (!reader_->read_row(row)) {
                    if (!bom_captured_) {
                        lib_utf8_bom_ = reader_->utf8_bom();
                        bom_captured_ = true;
                    }
                    lib_spec_chunks_ = static_cast<long long>(reader_->speculative_diagnostics().chunks);
                    eof = true;
                    return true;
                }
                if (!bom_captured_) {
                    lib_utf8_bom_ = reader_->utf8_bom();
                    bom_captured_ = true;
                }
                ++record_index_;
                if (row.size() != header_.size()) {
                    char rid[32];
                    std::snprintf(rid, sizeof(rid), "rec_%06lld", record_index_);
                    char msg[256];
                    std::snprintf(msg, sizeof(msg), "第 %lld 条逻辑记录列数异常：期望 %zu，实际 %zu", record_index_,
                                  header_.size(), row.size());
                    issue.code = "E_COLUMN_COUNT";
                    issue.message = msg;
                    issue.details = Json::object();
                    issue.details.set("record_id", Json::string(rid));
                    issue.details.set("logical_record_number", Json::integer(record_index_ + 1));
                    issue.details.set("expected_columns", Json::integer(static_cast<long long>(header_.size())));
                    issue.details.set("actual_columns", Json::integer(static_cast<long long>(row.size())));
                    issue.finalize();
                    return false;
                }
                std::vector<std::string> f;
                f.reserve(row.size());
                for (size_t i = 0; i < row.size(); ++i) f.push_back(row[i].get<std::string>());
                rows.push_back(std::move(f));
            }
            return true;
        } catch (const std::exception& e) {
            issue.code = "E_INTERNAL";
            issue.message = std::string("csv-parser read error: ") + e.what();
            issue.details = Json::object();
            issue.finalize();
            return false;
        } catch (...) {
            issue.code = "E_INTERNAL";
            issue.message = "csv-parser read error (unknown)";
            issue.details = Json::object();
            issue.finalize();
            return false;
        }
    }

    void close() override {
        reader_.reset();
        if (stream_ && stream_->is_open()) stream_->close();
    }

    Json call_evidence() const override {
        Json ev = Json::object();
        ev.set("path", Json::string(implementation_path()));
        ev.set("process_mode", Json::string("in_process"));
        ev.set("pid", Json::integer(static_cast<long long>(GetCurrentProcessId())));
        ev.set("library", Json::string("vincentlaucsb/csv-parser"));
        ev.set("library_version", Json::string("5.10.1"));
        ev.set("threading_requested", Json::boolean(cfg_.engine_id == "C"));
        if (cfg_.engine_id == "C") {
            ev.set("threads_requested", Json::integer(cfg_.threads));
            ev.set("chunk_size_config_bytes", Json::integer(cfg_.chunk_size));
        }
        if (lib_parse_worker_count_ >= 0) {
            ev.set("library_parse_worker_count", Json::integer(lib_parse_worker_count_));
            ev.set("library_chunk_size", Json::integer(lib_chunk_size_));
            ev.set("library_threading_enabled", Json::boolean(lib_threading_enabled_));
            ev.set("utf8_bom_detected", Json::boolean(lib_utf8_bom_));
            ev.set("speculative_chunks", Json::integer(lib_spec_chunks_));
        }
        return ev;
    }

private:
    ResolvedConfig cfg_;
    std::string input_;
    std::unique_ptr<std::ifstream> stream_;
    std::unique_ptr<csv::CSVReader> reader_;
    std::vector<std::string> header_;
    long long record_index_ = 0;
    long long lib_parse_worker_count_ = -1;
    long long lib_chunk_size_ = -1;
    bool lib_threading_enabled_ = false;
    bool lib_utf8_bom_ = false;
    bool bom_captured_ = false;
    long long lib_spec_chunks_ = 0;
};

} // namespace

std::unique_ptr<ICsvRecordReader> make_csvparser_reader(const ResolvedConfig& cfg, const ReaderOptions&,
                                                        ReadIssue&) {
    return std::make_unique<CsvParserReader>(cfg);
}

} // namespace statflow
