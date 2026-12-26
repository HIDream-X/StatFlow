#include "engines.h"
#include "support/util.h"
#include "support/pathutil.h"
#include <windows.h>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace statflow {
namespace {

std::vector<std::string> split_commas(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : line) {
        if (c == ',') { out.push_back(cur); cur.clear(); }
        else cur.push_back(c);
    }
    out.push_back(cur);
    return out;
}

// Engine A: native streaming CSV reader.
// Supports plain unquoted fields only; rejects UTF-8 BOM, quoted fields and embedded newlines
// with E_ENGINE_UNSUPPORTED and locates the first offending record/column.
class NativeReader : public ICsvRecordReader {
public:
    NativeReader(ResolvedConfig cfg) : cfg_(std::move(cfg)) {}

    std::string engine_id() const override { return "A"; }
    std::string config_id() const override { return cfg_.config_id; }
    std::string mode() const override { return "native_stream"; }
    std::string implementation_path() const override { return "native_cpp_ifstream_line_split"; }

    bool open(const std::string& input_path, std::vector<std::string>& header, ReadIssue& issue) override {
        input_ = input_path;
        in_.open(path_from_utf8(input_path), std::ios::binary);
        if (!in_) {
            issue.code = "E_IO_READ";
            issue.message = "输入文件不存在或不可读: " + input_path;
            issue.details = Json::object();
            issue.details.set("input", Json::string(input_path));
            issue.finalize();
            return false;
        }
        // Detect UTF-8 BOM: A explicitly does not support it.
        char bom[3] = {0, 0, 0};
        in_.read(bom, 3);
        std::streamsize got = in_.gcount();
        bool has_bom = (got == 3 && static_cast<unsigned char>(bom[0]) == 0xEF &&
                        static_cast<unsigned char>(bom[1]) == 0xBB && static_cast<unsigned char>(bom[2]) == 0xBF);
        if (has_bom) {
            issue = make_engine_unsupported_issue("A", false, "", false, "", "utf8_bom");
            issue.message = "A 自编基础解析仅支持普通无引号字段；输入含 UTF-8 BOM，请改用 B～F";
            return false;
        }
        in_.clear();
        in_.seekg(0, std::ios::beg);
        std::string line;
        if (!std::getline(in_, line)) {
            std::error_code ec;
            auto sz = std::filesystem::file_size(path_from_utf8(input_path), ec);
            issue.code = "E_EMPTY_INPUT";
            issue.message = "输入为空文件（无表头）";
            issue.details = Json::object();
            issue.details.set("size_bytes", Json::integer(ec ? 0 : static_cast<long long>(sz)));
            issue.finalize();
            return false;
        }
        if (!line.empty() && line.back() == '\r') line.pop_back();
        struct Offender { bool hit; long long col; };
        auto find_quote = [](const std::string& s, long long& col) -> bool {
            size_t q = s.find('"');
            if (q == std::string::npos) return false;
            long long idx = 1;
            for (size_t k = 0; k < q; ++k) if (s[k] == ',') ++idx;
            col = idx;
            return true;
        };
        long long col = 0;
        if (find_quote(line, col)) {
            char cidbuf[32];
            std::snprintf(cidbuf, sizeof(cidbuf), "col%02lld", col);
            issue = make_engine_unsupported_issue("A", false, "", true, cidbuf, "quoted_or_multiline_field");
            return false;
        }
        header_ = split_commas(line);
        header = header_;
        return true;
    }

    bool read_batch(size_t max_rows, std::vector<std::vector<std::string>>& rows, bool& eof,
                    ReadIssue& issue) override {
        rows.clear();
        eof = false;
        std::string line;
        while (rows.size() < max_rows) {
            if (g_cancel_flag) {
                issue.code = "E_CANCELLED";
                issue.message = "已取消";
                issue.details = Json::object();
                issue.finalize();
                return false;
            }
            if (!std::getline(in_, line)) {
                if (in_.bad()) {
                    issue.code = "E_IO_READ";
                    issue.message = "读取输入文件失败: " + input_;
                    issue.details = Json::object();
                    issue.finalize();
                    return false;
                }
                eof = true;
                return true;
            }
            if (!line.empty() && line.back() == '\r') line.pop_back();
            long long col = 0;
            if (line.find('"') != std::string::npos) {
                size_t q = line.find('"');
                col = 1;
                for (size_t k = 0; k < q; ++k) if (line[k] == ',') ++col;
                char rid[32], cidbuf[32];
                std::snprintf(rid, sizeof(rid), "rec_%06lld", record_index_ + 1);
                std::snprintf(cidbuf, sizeof(cidbuf), "col%02lld", col);
                issue = make_engine_unsupported_issue("A", true, rid, true, cidbuf, "quoted_or_multiline_field");
                return false;
            }
            ++record_index_;
            std::vector<std::string> f = split_commas(line);
            if (f.size() != header_.size()) {
                char rid[32];
                std::snprintf(rid, sizeof(rid), "rec_%06lld", record_index_);
                issue.code = "E_COLUMN_COUNT";
                char msg[256];
                std::snprintf(msg, sizeof(msg), "第 %lld 条逻辑记录列数异常：期望 %zu，实际 %zu", record_index_,
                              header_.size(), f.size());
                issue.message = msg;
                issue.details = Json::object();
                issue.details.set("record_id", Json::string(rid));
                issue.details.set("logical_record_number", Json::integer(record_index_ + 1));
                issue.details.set("expected_columns", Json::integer(static_cast<long long>(header_.size())));
                issue.details.set("actual_columns", Json::integer(static_cast<long long>(f.size())));
                issue.finalize();
                return false;
            }
            rows.push_back(std::move(f));
        }
        return true;
    }

    void cancel() override { g_cancel_flag = true; }

    void close() override {
        if (in_.is_open()) in_.close();
    }

    Json call_evidence() const override {
        Json ev = Json::object();
        ev.set("path", Json::string(implementation_path()));
        ev.set("process_mode", Json::string("in_process"));
        ev.set("pid", Json::integer(static_cast<long long>(GetCurrentProcessId())));
        ev.set("parser", Json::string("statflow_native_v1"));
        ev.set("supports_quoted_fields", Json::boolean(false));
        return ev;
    }

private:
    ResolvedConfig cfg_;
    std::string input_;
    std::ifstream in_;
    std::vector<std::string> header_;
    long long record_index_ = 0;
};

} // namespace

std::unique_ptr<ICsvRecordReader> make_native_reader(const ResolvedConfig& cfg, const ReaderOptions&,
                                                     ReadIssue&) {
    return std::make_unique<NativeReader>(cfg);
}

} // namespace statflow
