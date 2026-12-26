#include "engines.h"
#include "childpipe.h"
#include "support/util.h"
#include "support/pathutil.h"
#include <windows.h>
#include <cstdio>
#include <deque>
#include <memory>
#include <string>
#include <vector>

namespace statflow {
namespace {

std::string make_temp_log_path() {
    static unsigned long long counter = 0;
    ++counter;
    wchar_t tmp[MAX_PATH + 1];
    DWORD n = GetTempPathW(MAX_PATH, tmp);
    std::wstring dir = (n > 0 && n <= MAX_PATH) ? std::wstring(tmp) : std::wstring(L".");
    if (!dir.empty() && dir.back() != L'\\' && dir.back() != L'/') dir.push_back(L'\\');
    wchar_t name[256];
    std::swprintf(name, 256, L"statflow_worker_%lu_%llu_%llu.log",
                  static_cast<unsigned long>(GetCurrentProcessId()), counter,
                  static_cast<unsigned long long>(GetTickCount64()));
    return wide_to_utf8(dir + name);
}

void issue_from_worker_error(const Json& msg, ReadIssue& issue) {
    issue.code = msg.get_string("code", "E_INTERNAL");
    issue.message = msg.get_string("message", "python worker error");
    const Json* d = msg.find("details");
    issue.details = (d && d->is_object()) ? *d : Json::object();
    issue.finalize();
}

// Engines D/E/F: records are produced by a separate Python child process (statflow_worker.py)
// and streamed back to C++ in JSON-line batches over a pipe; worker logs go to stderr log file.
class PythonRecordReader : public ICsvRecordReader {
public:
    PythonRecordReader(ResolvedConfig cfg, ReaderOptions opts) : cfg_(std::move(cfg)), opts_(std::move(opts)) {}

    std::string engine_id() const override { return cfg_.engine_id; }
    std::string config_id() const override { return cfg_.config_id; }
    std::string mode() const override { return cfg_.mode; }
    std::string implementation_path() const override {
        if (cfg_.engine_id == "D")
            return "python_subprocess:statflow_worker.py --engine D (CPython stdlib csv.reader strict)";
        if (cfg_.engine_id == "E")
            return "python_subprocess:statflow_worker.py --engine E (pandas.read_csv full, dtype=str, v2)";
        return "python_subprocess:statflow_worker.py --engine F (pandas.read_csv chunksize=" +
               std::to_string(cfg_.chunk_rows) + ", dtype=str, v2)";
    }

    bool open(const std::string& input_path, std::vector<std::string>& header, ReadIssue& issue) override {
        input_ = input_path;
        if (opts_.worker_script.empty() || !file_exists(opts_.worker_script)) {
            issue.code = "E_MISSING_DEPENDENCY";
            issue.message = "未找到 statflow_worker.py（应位于 StatFlowCli.exe 同目录或 python/ 子目录）";
            issue.details = Json::object();
            issue.finalize();
            return false;
        }
        log_path_ = make_temp_log_path();
        std::vector<std::string> args;
        args.push_back(opts_.python_exe.empty() ? "python" : opts_.python_exe);
        args.push_back("-u");
        args.push_back(opts_.worker_script);
        args.push_back("--engine");
        args.push_back(cfg_.engine_id);
        args.push_back("--input");
        args.push_back(input_path);
        args.push_back("--batch-rows");
        args.push_back(std::to_string(opts_.batch_rows > 0 ? opts_.batch_rows : 1000));
        args.push_back("--profile");
        args.push_back(cfg_.profile);
        if (cfg_.engine_id == "F") {
            args.push_back("--chunk-rows");
            args.push_back(std::to_string(cfg_.chunk_rows));
        }
        std::string err;
        if (!child_.start(args, log_path_, err)) {
            issue.code = "E_MISSING_DEPENDENCY";
            issue.message = "无法启动 Python 子进程: " + err;
            issue.details = Json::object();
            issue.details.set("python", Json::string(basename_of(opts_.python_exe)));
            issue.finalize();
            return false;
        }
        child_pid_ = child_.pid();
        // Wait for the header or error message.
        for (;;) {
            std::string line, rerr;
            if (!child_.read_line(line, rerr)) {
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                issue.code = "E_INTERNAL";
                issue.message = "python worker exited before header (exit=" + std::to_string(code) + ")";
                issue.details = Json::object();
                issue.details.set("exit_code", Json::integer(code));
                issue.finalize();
                return false;
            }
            if (line.empty()) continue;
            Json msg;
            std::string jerr;
            if (!Json::parse(line, msg, jerr) || !msg.is_object()) {
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                issue.code = "E_INTERNAL";
                issue.message = "python worker produced invalid JSON before header: " + jerr;
                issue.details = Json::object();
                issue.details.set("exit_code", Json::integer(code));
                issue.details.set("parse_error", Json::string(jerr));
                issue.finalize();
                return false;
            }
            std::string type = msg.get_string("type");
            if (type == "header") {
                const Json* cols = msg.find("columns");
                header_.clear();
                if (cols && cols->is_array()) {
                    for (const auto& c : cols->arr) header_.push_back(c.is_string() ? c.sval : std::string());
                }
                const Json* impl = msg.find("impl");
                if (impl && impl->is_object()) worker_impl_ = *impl;
                header = header_;
                return true;
            }
            if (type == "error") {
                issue_from_worker_error(msg, issue);
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                return false;
            }
            issue.code = "E_INTERNAL";
            issue.message = "python worker sent unexpected message before header: " + type;
            issue.details = Json::object();
            issue.finalize();
            return false;
        }
    }

    bool read_batch(size_t max_rows, std::vector<std::vector<std::string>>& rows, bool& eof,
                    ReadIssue& issue) override {
        rows.clear();
        eof = false;
        if (g_cancel_flag) return cancelled(issue);
        while (!pending_.empty() && rows.size() < max_rows) {
            rows.push_back(std::move(pending_.front()));
            pending_.pop_front();
        }
        if (rows.size() >= max_rows) {
            eof = finished_ && pending_.empty();
            return true;
        }
        if (finished_) {
            eof = true;
            return true;
        }
        for (;;) {
            if (g_cancel_flag) return cancelled(issue);
            std::string line, rerr;
            if (!child_.read_line(line, rerr)) {
                if (!rerr.empty()) {
                    issue.code = "E_INTERNAL";
                    issue.message = "读取 Python 子进程输出失败: " + rerr;
                    issue.details = Json::object();
                    issue.finalize();
                    child_.terminate();
                    return false;
                }
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                issue.code = "E_INTERNAL";
                issue.message = "python worker exited unexpectedly (exit=" + std::to_string(code) + ")";
                issue.details = Json::object();
                issue.details.set("exit_code", Json::integer(code));
                issue.finalize();
                return false;
            }
            if (line.empty()) continue;
            Json msg;
            std::string jerr;
            if (!Json::parse(line, msg, jerr) || !msg.is_object()) {
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                issue.code = "E_INTERNAL";
                issue.message = "python worker produced invalid JSON: " + jerr;
                issue.details = Json::object();
                issue.details.set("exit_code", Json::integer(code));
                issue.details.set("parse_error", Json::string(jerr));
                issue.finalize();
                child_.terminate();
                return false;
            }
            std::string type = msg.get_string("type");
            if (type == "batch") {
                ++batches_received_;
                const Json* rj = msg.find("rows");
                if (rj && rj->is_array()) {
                    for (const auto& r : rj->arr) {
                        std::vector<std::string> row;
                        if (r.is_array()) {
                            row.reserve(r.arr.size());
                            for (const auto& v : r.arr) row.push_back(v.is_string() ? v.sval : std::string());
                        }
                        pending_.push_back(std::move(row));
                    }
                }
                while (!pending_.empty() && rows.size() < max_rows) {
                    rows.push_back(std::move(pending_.front()));
                    pending_.pop_front();
                }
                if (rows.size() >= max_rows) return true;
            } else if (type == "end") {
                total_rows_ = msg.get_int("total_rows", -1);
                const Json* impl = msg.find("impl");
                if (impl && impl->is_object()) {
                    const Json* chunks = impl->find("chunks_seen");
                    if (chunks) {
                        if (chunks->type == Json::Type::Int) chunks_seen_ = chunks->ival;
                        else if (chunks->type == Json::Type::Double) chunks_seen_ = static_cast<long long>(chunks->dval);
                    }
                }
                finished_ = true;
                int code = -1;
                if (child_.wait_exit(code, 10000)) child_exit_code_ = code;
                while (!pending_.empty() && rows.size() < max_rows) {
                    rows.push_back(std::move(pending_.front()));
                    pending_.pop_front();
                }
                eof = pending_.empty();
                return true;
            } else if (type == "error") {
                issue_from_worker_error(msg, issue);
                int code = -1;
                child_.wait_exit(code, 5000);
                child_exit_code_ = code;
                return false;
            } else {
                issue.code = "E_INTERNAL";
                issue.message = "python worker sent unknown message type: " + type;
                issue.details = Json::object();
                issue.finalize();
                child_.terminate();
                return false;
            }
        }
    }

    void cancel() override { child_.terminate(); }
    void raise_cancel_flag() {}

    void close() override {
        if (child_.started()) {
            int code = -1;
            if (child_.wait_exit(code, 200)) {
                if (child_exit_code_ < 0) child_exit_code_ = code;
            } else {
                child_.terminate();
            }
            stderr_bytes_ = child_.stderr_log_size();
            child_.close_handles();
        }
        if (!log_path_.empty()) {
            DeleteFileW(utf8_to_wide(log_path_).c_str());
        }
    }

    Json call_evidence() const override {
        Json ev = Json::object();
        ev.set("path", Json::string(implementation_path()));
        ev.set("process_mode", Json::string("child_process"));
        ev.set("parent_pid", Json::integer(static_cast<long long>(GetCurrentProcessId())));
        ev.set("child_pid", Json::integer(child_pid_ ? static_cast<long long>(child_pid_) : -1));
        ev.set("python_executable", Json::string(basename_of(opts_.python_exe)));
        ev.set("worker_script", Json::string(basename_of(opts_.worker_script)));
        ev.set("engine_arg", Json::string(cfg_.engine_id));
        ev.set("profile", Json::string(cfg_.profile));
        ev.set("batch_rows", Json::integer(static_cast<long long>(opts_.batch_rows)));
        if (cfg_.engine_id == "F") ev.set("chunk_rows", Json::integer(cfg_.chunk_rows));
        ev.set("batches_received", Json::integer(batches_received_));
        ev.set("records_total_worker_reported", Json::integer(total_rows_));
        if (cfg_.engine_id == "F") ev.set("chunks_seen", Json::integer(chunks_seen_));
        ev.set("child_exit_code", Json::integer(child_exit_code_));
        ev.set("worker_stderr_log_bytes", Json::integer(stderr_bytes_));
        if (worker_impl_.is_object()) ev.set("worker_impl", worker_impl_);
        return ev;
    }

private:
    bool cancelled(ReadIssue& issue) {
        child_.terminate();
        issue.code = "E_CANCELLED";
        issue.message = "已取消";
        issue.details = Json::object();
        issue.finalize();
        return false;
    }

    ResolvedConfig cfg_;
    ReaderOptions opts_;
    std::string input_;
    std::string log_path_;
    ChildPipe child_;
    std::vector<std::string> header_;
    std::deque<std::vector<std::string>> pending_;
    Json worker_impl_ = Json::object();
    long long batches_received_ = 0;
    long long total_rows_ = -1;
    long long chunks_seen_ = 0;
    long long stderr_bytes_ = 0;
    long long child_pid_ = 0;
    int child_exit_code_ = -1;
    bool finished_ = false;
};

} // namespace

std::unique_ptr<ICsvRecordReader> make_python_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                     ReadIssue&) {
    return std::make_unique<PythonRecordReader>(cfg, opts);
}

} // namespace statflow
