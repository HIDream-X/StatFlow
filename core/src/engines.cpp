#include "engines.h"
#include "strict_csv.h"
#include "support/util.h"
#include "support/pathutil.h"
#include <windows.h>
#include <cstdio>
#include <filesystem>

namespace statflow {

const std::vector<EngineInfo>& engine_infos() {
    static const std::vector<EngineInfo> infos = {
        {"A", "C++ 自编基础解析", "A_native_v1", "native_stream",
         EngineCaps{false, false, false, false, true},
         {"引号字段", "字段内逗号", "跨行字段", "UTF-8 BOM 输入"}},
        {"B", "C++ csv-parser 同步读取", "B_sync_csvparser_v5.10.1", "sync",
         EngineCaps{true, true, true, true, true}, {}},
        {"C", "C++ csv-parser 并行配置（固定总缓冲 20 MB）", "C_par2_buf20m_csvparser_v5.10.1", "parallel_fixed",
         EngineCaps{true, true, true, true, true}, {}},
        {"D", "Python 标准库 csv 逐条读取", "D_py3.13.5_csv", "py_stream",
         EngineCaps{true, true, true, true, true}, {}},
        {"E", "pandas 全量读取（v2）", "E_pandas3.0.1_full_v2", "pandas_full",
         EngineCaps{true, true, true, true, true}, {}},
        {"F", "pandas 分块读取（v2, c50000）", "F_pandas3.0.1_c50000_v2", "pandas_chunk",
         EngineCaps{true, true, true, true, true}, {}},
    };
    return infos;
}

const EngineInfo* find_engine_info(const std::string& engine_id) {
    for (const auto& e : engine_infos()) if (e.engine_id == engine_id) return &e;
    return nullptr;
}

namespace {
ReadIssue arg_issue(const std::string& code, const std::string& message) {
    ReadIssue is;
    is.code = code;
    is.message = message;
    is.finalize();
    return is;
}

bool all_digits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}

// engine prefix of a CsvBench/StatFlow config id: leading letter before '_' ("A_native_v1" -> "A")
std::string config_engine_prefix(const std::string& config_id) {
    size_t p = config_id.find('_');
    if (p == std::string::npos || p == 0) return std::string();
    return config_id.substr(0, p);
}
} // namespace

bool resolve_engine_config(const std::string& engine_id, const std::string& requested_config_id,
                           ResolvedConfig& out, ReadIssue& issue) {
    const EngineInfo* info = find_engine_info(engine_id);
    if (!info) {
        issue = arg_issue("E_UNKNOWN_ENGINE", "未知引擎: " + engine_id + "（可用: A B C D E F）");
        return false;
    }
    std::string cid = requested_config_id.empty() ? info->default_config_id : requested_config_id;
    out = ResolvedConfig{};
    out.engine_id = engine_id;
    out.config_id = cid;
    out.mode = info->mode;
    out.profile = "v2";

    // A config id that clearly belongs to another engine
    std::string pref = config_engine_prefix(cid);
    if (!pref.empty() && pref != engine_id && pref.size() == 1 && pref[0] >= 'A' && pref[0] <= 'F' &&
        cid.find('_') != std::string::npos) {
        if (pref == "A" || pref == "B" || pref == "C" || pref == "D" || pref == "E" || pref == "F") {
            issue = arg_issue("E_ENGINE_CONFIG_MISMATCH",
                              "配置 " + cid + " 属于引擎 " + pref + "，与 --engine " + engine_id + " 不匹配");
            return false;
        }
    }

    if (engine_id == "A") {
        if (cid == "A_native_v1") { out.threads = 1; return true; }
        issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid + "（引擎 A 仅支持 A_native_v1）");
        return false;
    }
    if (engine_id == "B") {
        if (cid == "B_sync_csvparser_v5.10.1") { out.threads = 1; return true; }
        issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid + "（引擎 B 仅支持 B_sync_csvparser_v5.10.1）");
        return false;
    }
    if (engine_id == "C") {
        // C_par<N>_buf<M>m_csvparser_v5.10.1
        const std::string pre = "C_par";
        const std::string suf = "_buf";
        const std::string tail = "m_csvparser_v5.10.1";
        if (cid.rfind(pre, 0) == 0 && cid.size() > pre.size() + suf.size() + tail.size() &&
            cid.substr(cid.size() - tail.size()) == tail) {
            size_t bp = cid.find(suf, pre.size());
            if (bp != std::string::npos) {
                std::string ns = cid.substr(pre.size(), bp - pre.size());
                std::string ms = cid.substr(bp + suf.size(), cid.size() - tail.size() - bp - suf.size());
                int n = 0, mb = 0;
                if (all_digits(ns) && all_digits(ms) && parse_strict_int(ns, n) && parse_strict_int(ms, mb) &&
                    n >= 1 && mb >= 1) {
                    out.threads = n;
                    out.chunk_size = static_cast<long long>(mb) * 1000000LL;
                    return true;
                }
            }
        }
        issue = arg_issue("E_UNKNOWN_CONFIG",
                          "未知配置: " + cid + "（引擎 C 仅支持固定缓冲配置 C_par<N>_buf<M>m_csvparser_v5.10.1；"
                          "旧的自动缓冲/未固定缓冲配置不作为 StatFlow 产品配置）");
        return false;
    }
    if (engine_id == "D") {
        if (cid == "D_py3.13.5_csv") { out.threads = 1; return true; }
        issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid + "（引擎 D 仅支持 D_py3.13.5_csv）");
        return false;
    }
    if (engine_id == "E") {
        if (cid == "E_pandas3.0.1_full_v2") { return true; }
        if (cid == "E_pandas3.0.1_full") {
            issue = arg_issue("E_UNKNOWN_CONFIG",
                              "配置 E_pandas3.0.1_full 为旧 CsvBench v1 实现，不能与 v2 混算；StatFlow 仅接受 E_pandas3.0.1_full_v2");
            return false;
        }
        issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid + "（引擎 E 仅支持 E_pandas3.0.1_full_v2）");
        return false;
    }
    if (engine_id == "F") {
        const std::string pre = "F_pandas3.0.1_c";
        const std::string suf = "_v2";
        if (cid.rfind(pre, 0) == 0 && cid.size() > pre.size() + suf.size() &&
            cid.substr(cid.size() - suf.size()) == suf) {
            std::string ns = cid.substr(pre.size(), cid.size() - pre.size() - suf.size());
            int n = 0;
            if (all_digits(ns) && parse_strict_int(ns, n) && n >= 1) {
                out.chunk_rows = n;
                return true;
            }
        }
        if (cid.rfind(pre, 0) == 0 && cid.find("_v2") == std::string::npos) {
            issue = arg_issue("E_UNKNOWN_CONFIG",
                              "配置 " + cid + " 为旧 CsvBench v1 实现，不能与 v2 混算；StatFlow 仅接受 F_pandas3.0.1_c<N>_v2");
            return false;
        }
        issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid + "（引擎 F 仅支持 F_pandas3.0.1_c<N>_v2）");
        return false;
    }
    issue = arg_issue("E_UNKNOWN_CONFIG", "未知配置: " + cid);
    return false;
}

std::string resolve_python_executable() {
    std::string env = get_env("STATFLOW_PYTHON");
    if (!env.empty()) return env;
    return "python";
}

bool python_executable_available() {
    std::string py = resolve_python_executable();
    if (py.find('\\') != std::string::npos || py.find('/') != std::string::npos ||
        (py.size() > 1 && py[1] == ':')) {
        return file_exists(py);
    }
    wchar_t found[MAX_PATH + 1];
    DWORD n = SearchPathW(nullptr, utf8_to_wide(py).c_str(), L".exe", MAX_PATH, found, nullptr);
    return n > 0 && n <= MAX_PATH;
}

std::string resolve_worker_script() {
    std::string env = get_env("STATFLOW_PYTHON_WORKER");
    if (!env.empty()) return env;  // tests intentionally point to a crashing worker; existence checked by launcher
    std::string exe_dir = executable_dir();
    std::vector<std::string> cands = {
        exe_dir + "\\statflow_worker.py",
        exe_dir + "/statflow_worker.py",
        exe_dir + "\\python\\statflow_worker.py",
        exe_dir + "/../python/statflow_worker.py",
        exe_dir + "/../../python/statflow_worker.py",
#ifdef STATFLOW_SOURCE_DIR
        std::string(STATFLOW_SOURCE_DIR) + "/python/statflow_worker.py",
#endif
    };
    for (const auto& c : cands) {
        if (file_exists(c)) return c;
    }
    return std::string();
}

std::unique_ptr<ICsvRecordReader> create_reader(const ResolvedConfig& cfg, const ReaderOptions& opts,
                                                ReadIssue& issue) {
    if (cfg.engine_id == "A") return make_native_reader(cfg, opts, issue);
    if (cfg.engine_id == "B" || cfg.engine_id == "C") return make_csvparser_reader(cfg, opts, issue);
    if (cfg.engine_id == "D" || cfg.engine_id == "E" || cfg.engine_id == "F")
        return make_python_reader(cfg, opts, issue);
    issue.code = "E_UNKNOWN_ENGINE";
    issue.message = "未知引擎: " + cfg.engine_id;
    issue.finalize();
    return nullptr;
}

ReadIssue make_engine_unsupported_issue(const std::string& engine_id, bool has_record, const std::string& record_id,
                                        bool has_column, const std::string& column_id, const std::string& reason) {
    ReadIssue is;
    is.code = "E_ENGINE_UNSUPPORTED";
    is.message = engine_id + " 自编基础解析仅支持普通无引号字段；输入包含引号字段/字段内逗号/跨行，请改用 B～F";
    if (engine_id != "A") {
        is.message = "引擎 " + engine_id + " 不支持当前输入";
    }
    Json d = Json::object();
    d.set("reason", Json::string(reason));
    d.set("first_offending_record_id", has_record ? Json::string(record_id) : Json::null());
    d.set("first_offending_column_id", has_column ? Json::string(column_id) : Json::null());
    Json alt = Json::array();
    for (const char* e : {"B", "C", "D", "E", "F"}) alt.push(Json::string(e));
    d.set("alternatives", alt);
    is.details = d;
    is.finalize();
    return is;
}

EngineAvailability check_engine_availability(const std::string& engine_id, const std::string& input_path) {
    EngineAvailability av;
    if (engine_id == "B" || engine_id == "C") return av;  // csv-parser present in build; input errors surface on read
    if (engine_id == "D" || engine_id == "E" || engine_id == "F") {
        if (!python_executable_available()) {
            av.available = false;
            av.status = "missing_dependency";
            av.reason_code = "E_MISSING_DEPENDENCY";
            av.reason = "未找到 Python 可执行文件（STATFLOW_PYTHON 或 PATH 中的 python）";
            return av;
        }
        if (resolve_worker_script().empty()) {
            av.available = false;
            av.status = "missing_dependency";
            av.reason_code = "E_MISSING_DEPENDENCY";
            av.reason = "未找到 statflow_worker.py（应位于 StatFlowCli.exe 同目录或 python/ 子目录）";
            return av;
        }
        return av;
    }
    if (engine_id != "A") return av;

    // Engine A: scan with the strict format parser and find the first quoted field / BOM.
    std::string raw;
    if (!read_file_bytes(input_path, raw)) {
        av.available = false;
        av.status = "unsupported";
        av.reason_code = "E_ENGINE_UNSUPPORTED";
        av.reason = "输入文件无法读取";
        return av;
    }
    const bool bom = raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
                     static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF;
    if (bom) {
        av.available = false;
        av.status = "unsupported";
        av.reason_code = "E_ENGINE_UNSUPPORTED";
        av.reason = "输入含 UTF-8 BOM；A 仅支持无 BOM 的 UTF-8 普通 CSV，禁止静默切换";
        return av;
    }
    if (raw.empty()) {
        av.available = false;
        av.status = "unsupported";
        av.reason_code = "E_ENGINE_UNSUPPORTED";
        av.reason = "输入为空文件（无表头）；A 无法读取，禁止静默切换";
        return av;
    }
    size_t bad = utf8_first_invalid(raw);
    if (bad != std::string::npos) {
        av.available = false;
        av.status = "unsupported";
        av.reason_code = "E_ENGINE_UNSUPPORTED";
        av.reason = "输入不是合法 UTF-8；A 无法读取，禁止静默切换";
        return av;
    }
    StrictRecordParser parser(raw);
    long long record_no = 0;
    for (;;) {
        std::vector<StrictField> fields;
        bool had_nl = false;
        StrictParseError perr;
        StrictRecordParser::Status st = parser.next(fields, had_nl, perr);
        if (st == StrictRecordParser::Status::Error) {
            av.available = false;
            av.status = "unsupported";
            av.reason_code = "E_ENGINE_UNSUPPORTED";
            av.reason = "输入不是合法 CSV（" + perr.code + "）；A 无法读取，禁止静默切换";
            return av;
        }
        if (st == StrictRecordParser::Status::Eof) return av;
        ++record_no;
        for (size_t j = 0; j < fields.size(); ++j) {
            if (fields[j].quoted) {
                av.available = false;
                av.status = "unsupported";
                av.reason_code = "E_ENGINE_UNSUPPORTED";
                av.reason = "输入含引号字段、字段内逗号与跨行；A 仅支持普通无引号格式，禁止静默切换";
                if (record_no > 1) {
                    av.has_record = true;
                    char rid[32];
                    std::snprintf(rid, sizeof(rid), "rec_%06lld", record_no - 1);
                    av.first_offending_record_id = rid;
                }
                av.has_column = true;
                char cid[32];
                std::snprintf(cid, sizeof(cid), "col%02zu", j + 1);
                av.first_offending_column_id = cid;
                return av;
            }
        }
    }
}

} // namespace statflow
