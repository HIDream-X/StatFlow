#include "Batch.h"
#include "Environment.h"
#include "Json.h"
#include "Model.h"
#include "PathUtil.h"
#include "ProcessRunner.h"
#include "Sha256.h"
#include "Targets.h"
#include "Validator.h"

#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <optional>
#include <set>
#include <sstream>
#include <tuple>
#include <vector>

namespace csvbench {
namespace fs = std::filesystem;
namespace {

volatile LONG g_interrupt_flag = 0;

BOOL WINAPI ctrl_handler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT || type == CTRL_CLOSE_EVENT) {
        g_interrupt_flag = 1;
        return TRUE;
    }
    return FALSE;
}

bool write_text(const fs::path& path, const std::string& content) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(content.data(), static_cast<std::streamsize>(content.size()));
    return static_cast<bool>(out);
}

std::string dirname_utf8(const std::string& path) {
    size_t p = path.find_last_of("\\/");
    if (p == std::string::npos) return std::string(".");
    if (p == 0) return path.substr(0, 1);
    return path.substr(0, p);
}

std::string join_path_utf8(const std::string& base, const std::string& rel) {
    if (rel.empty()) return base;
    if (rel.size() > 1 && rel[1] == ':') return rel;
    if (rel[0] == '/' || rel[0] == '\\') return rel;
    if (base.empty()) return rel;
    std::string b = base;
    if (b.back() != '\\' && b.back() != '/') b.push_back('/');
    return b + rel;
}

std::string pad_num(long long n, int width) {
    std::string s = std::to_string(n);
    while (static_cast<int>(s.size()) < width) s = "0" + s;
    return s;
}

uint64_t splitmix64(uint64_t x) {
    x += 0x9e3779b97f4a7c15ull;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ull;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}

uint64_t fnv1a(const std::string& s) {
    uint64_t h = 1469598103934665603ull;
    for (unsigned char c : s) { h ^= c; h *= 1099511628211ull; }
    return h;
}

void deterministic_shuffle(std::vector<int>& v, uint64_t seed) {
    for (size_t i = v.size(); i > 1; --i) {
        uint64_t r = splitmix64(seed + static_cast<uint64_t>(i) * 0x9e3779b97f4a7c15ull);
        size_t j = static_cast<size_t>(r % i);
        std::swap(v[i - 1], v[j]);
    }
}

Json sorted_json(const Json& j) {
    if (j.type == Json::Type::Object) {
        std::vector<std::pair<std::string, Json>> kv = j.obj;
        std::sort(kv.begin(), kv.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
        Json o = Json::object();
        for (const auto& p : kv) o.set(p.first, sorted_json(p.second));
        return o;
    }
    if (j.type == Json::Type::Array) {
        Json a = Json::array();
        for (const auto& x : j.arr) a.push(sorted_json(x));
        return a;
    }
    return j;
}

std::string canonical_json(const Json& j) { return sorted_json(j).dump(false); }

// ---------- run record parse/write ----------
const std::vector<std::string>& check_columns() {
    static const std::vector<std::string> cols = {
        "check_id", "check_scope", "batch_id", "environment_id", "phase", "run_id", "dataset_id",
        "file_sha256", "method", "config_id", "check_type",
        "expected_row_count", "expected_column_count", "expected_sum", "expected_min", "expected_max",
        "expected_mean", "expected_content_sha256", "actual_row_count", "actual_column_count",
        "actual_sum", "actual_min", "actual_max", "actual_mean", "actual_content_sha256",
        "result", "valid", "error_code", "error_message"};
    return cols;
}

std::vector<std::string> summary_columns() {
    return {"batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes",
            "method", "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows", "phase",
            "n_valid", "n_failed", "complete", "run_ids",
            "elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
            "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"};
}

Json run_to_json(const RunRecord& r) {
    Json o = Json::object();
    o.set("schema_version", Json::string(r.schema_version));
    o.set("batch_id", Json::string(r.batch_id));
    o.set("run_id", Json::string(r.run_id));
    o.set("phase", Json::string(r.phase));
    o.set("repeat_index", Json::integer(r.repeat_index));
    o.set("environment_id", Json::string(r.environment_id));
    o.set("dataset_id", Json::string(r.dataset_id));
    o.set("file_sha256", Json::string(r.file_sha256));
    o.set("file_size_bytes", Json::integer(r.file_size_bytes));
    o.set("data_type", Json::string(r.data_type));
    o.set("method", Json::string(r.method));
    o.set("config_id", Json::string(r.config_id));
    o.set("mode", Json::string(r.mode));
    o.set("threads_requested", r.threads_requested ? Json::integer(*r.threads_requested) : Json::null());
    o.set("threads_actual", r.threads_actual ? Json::integer(*r.threads_actual) : Json::null());
    o.set("chunk_rows", r.chunk_rows ? Json::integer(*r.chunk_rows) : Json::null());
    o.set("elapsed_ms", r.elapsed_ms ? Json::number(*r.elapsed_ms) : Json::null());
    o.set("total_ms", r.total_ms ? Json::number(*r.total_ms) : Json::null());
    o.set("baseline_ws_bytes", r.baseline_ws_bytes ? Json::integer(*r.baseline_ws_bytes) : Json::null());
    o.set("peak_ws_bytes", r.peak_ws_bytes ? Json::integer(*r.peak_ws_bytes) : Json::null());
    o.set("row_count", r.row_count ? Json::integer(*r.row_count) : Json::null());
    o.set("column_count", r.column_count ? Json::integer(*r.column_count) : Json::null());
    o.set("sum", r.sum ? Json::integer(*r.sum) : Json::null());
    o.set("min", r.min ? Json::integer(*r.min) : Json::null());
    o.set("max", r.max ? Json::integer(*r.max) : Json::null());
    o.set("mean", r.mean ? Json::number(*r.mean) : Json::null());
    o.set("check_id", r.check_id ? Json::string(*r.check_id) : Json::null());
    o.set("status", Json::string(r.status));
    o.set("valid", Json::boolean(r.valid));
    if (r.error.present) {
        Json e = Json::object();
        e.set("code", Json::string(r.error.code));
        e.set("message", Json::string(r.error.message));
        o.set("error", e);
    } else {
        o.set("error", Json::null());
    }
    return o;
}

template <typename T>
bool get_opt_int_field(const Json& j, const std::string& key, std::optional<T>& out, bool& present) {
    const Json* p = j.find(key);
    present = (p != nullptr);
    if (!p) return false;
    if (p->is_null()) { out = std::nullopt; return true; }
    if (p->type == Json::Type::Int) { out = static_cast<T>(p->ival); return true; }
    return false;
}

bool get_opt_double_field(const Json& j, const std::string& key, std::optional<double>& out, bool& present) {
    const Json* p = j.find(key);
    present = (p != nullptr);
    if (!p) return false;
    if (p->is_null()) { out = std::nullopt; return true; }
    if (p->type == Json::Type::Double) { out = p->dval; return true; }
    if (p->type == Json::Type::Int) { out = static_cast<double>(p->ival); return true; }
    return false;
}

bool parse_run_record(const Json& j, RunRecord& r, std::string& err) {
    if (!j.is_object()) { err = "run record is not an object"; return false; }
    const char* req_str[] = {"schema_version", "batch_id", "run_id", "phase", "environment_id", "dataset_id",
                             "file_sha256", "data_type", "method", "config_id", "mode", "status"};
    for (const char* k : req_str) {
        const Json* p = j.find(k);
        if (!p || !p->is_string()) { err = std::string("missing/invalid string field ") + k; return false; }
    }
    const Json* rep = j.find("repeat_index");
    const Json* fsz = j.find("file_size_bytes");
    const Json* valid = j.find("valid");
    if (!rep || rep->type != Json::Type::Int || !fsz || fsz->type != Json::Type::Int || !valid || valid->type != Json::Type::Bool) {
        err = "missing/invalid repeat_index/file_size_bytes/valid"; return false;
    }
    r = RunRecord();
    r.schema_version = j.get_string("schema_version");
    r.batch_id = j.get_string("batch_id");
    r.run_id = j.get_string("run_id");
    r.phase = j.get_string("phase");
    r.repeat_index = static_cast<int>(rep->ival);
    r.environment_id = j.get_string("environment_id");
    r.dataset_id = j.get_string("dataset_id");
    r.file_sha256 = j.get_string("file_sha256");
    r.file_size_bytes = fsz->ival;
    r.data_type = j.get_string("data_type");
    r.method = j.get_string("method");
    r.config_id = j.get_string("config_id");
    r.mode = j.get_string("mode");
    r.status = j.get_string("status");
    r.valid = valid->bval;

    bool pres = false;
    if (!get_opt_int_field(j, "threads_requested", r.threads_requested, pres) || !pres) { err = "missing/invalid threads_requested"; return false; }
    if (!get_opt_int_field(j, "threads_actual", r.threads_actual, pres) || !pres) { err = "missing/invalid threads_actual"; return false; }
    if (!get_opt_int_field(j, "chunk_rows", r.chunk_rows, pres) || !pres) { err = "missing/invalid chunk_rows"; return false; }
    if (!get_opt_double_field(j, "elapsed_ms", r.elapsed_ms, pres) || !pres) { err = "missing/invalid elapsed_ms"; return false; }
    if (!get_opt_double_field(j, "total_ms", r.total_ms, pres) || !pres) { err = "missing/invalid total_ms"; return false; }
    if (!get_opt_int_field(j, "baseline_ws_bytes", r.baseline_ws_bytes, pres) || !pres) { err = "missing/invalid baseline_ws_bytes"; return false; }
    if (!get_opt_int_field(j, "peak_ws_bytes", r.peak_ws_bytes, pres) || !pres) { err = "missing/invalid peak_ws_bytes"; return false; }
    if (!get_opt_int_field(j, "row_count", r.row_count, pres) || !pres) { err = "missing/invalid row_count"; return false; }
    if (!get_opt_int_field(j, "column_count", r.column_count, pres) || !pres) { err = "missing/invalid column_count"; return false; }
    if (!get_opt_int_field(j, "sum", r.sum, pres) || !pres) { err = "missing/invalid sum"; return false; }
    if (!get_opt_int_field(j, "min", r.min, pres) || !pres) { err = "missing/invalid min"; return false; }
    if (!get_opt_int_field(j, "max", r.max, pres) || !pres) { err = "missing/invalid max"; return false; }
    if (!get_opt_double_field(j, "mean", r.mean, pres) || !pres) { err = "missing/invalid mean"; return false; }
    const Json* chk = j.find("check_id");
    if (!chk) { err = "missing check_id"; return false; }
    if (chk->is_null()) r.check_id = std::nullopt;
    else if (chk->is_string()) r.check_id = chk->sval;
    else { err = "invalid check_id"; return false; }
    const Json* er = j.find("error");
    if (!er) { err = "missing error"; return false; }
    if (er->is_null()) r.error = ErrorInfo::none();
    else if (er->is_object() && er->find("code") && er->find("code")->is_string() &&
             er->find("message") && er->find("message")->is_string()) {
        r.error = ErrorInfo::make(er->get_string("code"), er->get_string("message"));
    } else { err = "invalid error object"; return false; }
    return true;
}

bool read_runs_file(const std::string& path, std::vector<RunRecord>& out, std::string& err, int& exit_code,
                    bool reject_duplicates = true) {
    out.clear();
    std::string text;
    if (!read_file_bytes(path, text)) { err = "cannot read runs file: " + path; exit_code = 3; return false; }
    std::set<std::string> ids;
    std::istringstream iss(text);
    std::string line;
    size_t line_no = 0;
    while (std::getline(iss, line)) {
        ++line_no;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        Json j;
        std::string jerr;
        if (!Json::parse(line, j, jerr)) {
            err = "runs.jsonl line " + std::to_string(line_no) + " JSON parse error: " + jerr;
            exit_code = 4;
            return false;
        }
        if (!j.is_object() || j.get_string("schema_version", "") != kSchemaVersion) {
            std::string ver = j.is_object() ? j.get_string("schema_version", "") : "";
            err = "unsupported or missing schema_version in runs.jsonl line " + std::to_string(line_no) + ": '" + ver + "'";
            exit_code = 5;
            return false;
        }
        RunRecord r;
        std::string perr;
        if (!parse_run_record(j, r, perr)) {
            err = "runs.jsonl line " + std::to_string(line_no) + " invalid: " + perr;
            exit_code = 4;
            return false;
        }
        if (reject_duplicates && !ids.insert(r.run_id).second) {
            err = "duplicate run_id in runs.jsonl: " + r.run_id;
            exit_code = 6;
            return false;
        }
        out.push_back(std::move(r));
    }
    return true;
}

// ---------- summary builder ----------
std::string fmt_num6(double v) {
    if (std::fabs(v - std::round(v)) < 1e-12 && std::fabs(v) < 1e15) {
        return std::to_string(static_cast<long long>(std::llround(v)));
    }
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%.6f", v);
    std::string s(buf);
    while (!s.empty() && s.back() == '0') s.pop_back();
    if (!s.empty() && s.back() == '.') s.pop_back();
    return s;
}

std::string opt_num6(const std::optional<double>& v) { return v ? fmt_num6(*v) : std::string(); }
std::string opt_int(const std::optional<long long>& v) { return v ? std::to_string(*v) : std::string(); }
std::string opt_int_small(const std::optional<int>& v) { return v ? std::to_string(*v) : std::string(); }

struct GroupKey {
    std::string batch_id, environment_id, dataset_id, file_sha256, data_type, method, config_id, mode, phase;
    long long file_size_bytes = 0;
    std::optional<int> threads_requested, chunk_rows;
    bool operator<(const GroupKey& o) const {
        return std::tie(batch_id, environment_id, dataset_id, file_sha256, data_type, file_size_bytes,
                        method, config_id, mode, threads_requested, chunk_rows, phase) <
               std::tie(o.batch_id, o.environment_id, o.dataset_id, o.file_sha256, o.data_type, o.file_size_bytes,
                        o.method, o.config_id, o.mode, o.threads_requested, o.chunk_rows, o.phase);
    }
};

struct GroupData {
    GroupKey key;
    std::vector<const RunRecord*> recs;
};

double quantile_linear_sorted(const std::vector<double>& s, double p) {
    if (s.empty()) return 0.0;
    if (s.size() == 1) return s[0];
    double pos = p * static_cast<double>(s.size() - 1);
    size_t lo = static_cast<size_t>(std::floor(pos));
    size_t hi = static_cast<size_t>(std::ceil(pos));
    if (lo == hi) return s[lo];
    double frac = pos - static_cast<double>(lo);
    return s[lo] + (s[hi] - s[lo]) * frac;
}

std::string build_summary_csv(const std::vector<RunRecord>& records, int required_valid, size_t* groups_out = nullptr, size_t* complete_out = nullptr) {
    std::map<GroupKey, GroupData> groups;
    std::vector<GroupKey> order;
    for (const auto& r : records) {
        GroupKey k;
        k.batch_id = r.batch_id; k.environment_id = r.environment_id; k.dataset_id = r.dataset_id;
        k.file_sha256 = r.file_sha256; k.data_type = r.data_type; k.file_size_bytes = r.file_size_bytes;
        k.method = r.method; k.config_id = r.config_id; k.mode = r.mode; k.phase = r.phase;
        k.threads_requested = r.threads_requested; k.chunk_rows = r.chunk_rows;
        if (!groups.count(k)) order.push_back(k);
        auto& g = groups[k];
        if (g.recs.empty()) g.key = k;
        g.recs.push_back(&r);
    }
    auto cols = summary_columns();
    std::string out;
    for (size_t i = 0; i < cols.size(); ++i) { if (i) out.push_back(','); out += cols[i]; }
    out.push_back('\n');
    size_t complete_count = 0;
    for (const auto& k : order) {
        const auto& g = groups[k];
        std::vector<const RunRecord*> valid;
        for (auto* r : g.recs) if (r->status == "ok" && r->valid) valid.push_back(r);
        int n_valid = static_cast<int>(valid.size());
        int n_failed = static_cast<int>(g.recs.size()) - n_valid;
        // Only formal groups with exactly the planned number of valid repeats are complete.
        bool complete = (k.phase == "formal" && n_valid == required_valid && required_valid > 0);
        if (complete) ++complete_count;
        std::string run_ids;
        for (size_t i = 0; i < g.recs.size(); ++i) { if (i) run_ids.push_back('|'); run_ids += g.recs[i]->run_id; }
        std::set<int> actuals;
        for (auto* r : g.recs) if (r->threads_actual) actuals.insert(*r->threads_actual);
        std::string actual_vals;
        for (int v : actuals) { if (!actual_vals.empty()) actual_vals.push_back('|'); actual_vals += std::to_string(v); }
        std::string q1, med, q3, tmed, thrmed, pmed, pmax, rmed;
        if (complete) {
            std::vector<double> elapsed, total, thr, peak, ratio;
            for (auto* r : valid) {
                double e = r->elapsed_ms.value_or(0.0);
                elapsed.push_back(e);
                total.push_back(r->total_ms.value_or(0.0));
                thr.push_back(static_cast<double>(r->file_size_bytes) / 1000000.0 / (e / 1000.0));
                double pk = static_cast<double>(r->peak_ws_bytes.value_or(0));
                peak.push_back(pk);
                ratio.push_back(static_cast<double>(r->peak_ws_bytes.value_or(0)) / static_cast<double>(r->file_size_bytes));
            }
            std::sort(elapsed.begin(), elapsed.end());
            std::sort(total.begin(), total.end());
            std::sort(thr.begin(), thr.end());
            std::sort(peak.begin(), peak.end());
            std::sort(ratio.begin(), ratio.end());
            q1 = fmt_num6(quantile_linear_sorted(elapsed, 0.25));
            med = fmt_num6(quantile_linear_sorted(elapsed, 0.50));
            q3 = fmt_num6(quantile_linear_sorted(elapsed, 0.75));
            tmed = fmt_num6(quantile_linear_sorted(total, 0.50));
            thrmed = fmt_num6(quantile_linear_sorted(thr, 0.50));
            pmed = fmt_num6(quantile_linear_sorted(peak, 0.50) / 1000000.0);
            pmax = fmt_num6(peak.back() / 1000000.0);
            rmed = fmt_num6(quantile_linear_sorted(ratio, 0.50));
        }
        std::vector<std::string> vals = {
            k.batch_id, k.environment_id, k.dataset_id, k.file_sha256, k.data_type,
            std::to_string(k.file_size_bytes), k.method, k.config_id, k.mode,
            opt_int_small(k.threads_requested), actual_vals, opt_int_small(k.chunk_rows), k.phase,
            std::to_string(n_valid), std::to_string(n_failed), complete ? "true" : "false", run_ids,
            q1, med, q3, tmed, thrmed, pmed, pmax, rmed,
        };
        for (size_t i = 0; i < vals.size(); ++i) { if (i) out.push_back(','); out += json_escape_csv(vals[i]); }
        out.push_back('\n');
    }
    if (groups_out) *groups_out = order.size();
    if (complete_out) *complete_out = complete_count;
    return out;
}

// ---------- plan ----------
struct BDataset {
    std::string dataset_id, data_type, path, file_sha256;
    long long file_size_bytes = 0, row_count = 0, column_count = 0;
    ExpectedAnswer expected;
    FullVerifyOutcome full;
    bool sample_only = false;
};

struct BCase {
    int dataset_idx = 0;
    int config_idx = 0;
    int case_no = 0;
    std::string dataset_id, config_id;
};

struct BItem {
    int case_idx = 0;
    std::string phase;
    int repeat_index = 0;
    std::string run_id;
    std::string key() const { return phase + "|" + std::to_string(repeat_index) + "|"; }
};

struct BPlan {
    std::string batch_id, phase, declared_env_id, manifest_file, plan_dir, raw_text;
    long long random_seed = 0, timeout_ms = 60000;
    int runs_per_config = 5, warmup_per_config = 3;
    bool sample_only = false;
    bool thread_evidence = false;
    std::vector<BDataset> datasets;
    std::vector<Config> configs;
    std::vector<BCase> cases;
    std::vector<BItem> items;
};

bool parse_int_json_field(const Json& j, const std::string& key, long long& out) {
    const Json* p = j.find(key);
    if (!p || p->type != Json::Type::Int) return false;
    out = p->ival;
    return true;
}

bool load_plan(const std::string& plan_path, bool allow_formal, BPlan& plan, std::string& err, int& exit_code) {
    plan = BPlan();
    plan.plan_dir = dirname_utf8(plan_path);
    if (!read_file_bytes(plan_path, plan.raw_text)) { err = "cannot read plan file: " + plan_path; exit_code = 3; return false; }
    Json pj;
    std::string jerr;
    if (!Json::parse(plan.raw_text, pj, jerr)) { err = "plan JSON parse error: " + jerr; exit_code = 4; return false; }
    if (!pj.is_object()) { err = "plan must be a JSON object"; exit_code = 4; return false; }
    std::string ver = pj.get_string("schema_version", "");
    if (ver != kSchemaVersion) { err = "unsupported plan schema_version: '" + ver + "'"; exit_code = 5; return false; }
    plan.batch_id = pj.get_string("batch_id", "");
    plan.phase = pj.get_string("phase", "");
    plan.declared_env_id = pj.get_string("environment_id", "");
    plan.manifest_file = pj.get_string("manifest_file", "");
    if (plan.batch_id.empty() || plan.manifest_file.empty()) { err = "plan missing batch_id/manifest_file"; exit_code = 4; return false; }
    if (plan.batch_id.size() > 30) { err = "batch_id too long (max 30 to keep check_id <=64)"; exit_code = 4; return false; }
    for (char c : plan.batch_id) {
        bool okc = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.';
        if (!okc) { err = "batch_id contains invalid character"; exit_code = 4; return false; }
    }
    if (plan.phase != "sample" && plan.phase != "pilot" && plan.phase != "formal") {
        err = "plan phase must be sample, pilot or formal"; exit_code = 4; return false;
    }
    plan.sample_only = pj.get_bool("sample_only", false);
    if (plan.phase == "formal") {
        if (!allow_formal) { err = "formal batch refused: requires explicit --allow-formal after user starts formal measurement"; exit_code = 4; return false; }
        if (plan.sample_only || plan.batch_id.rfind("sample_", 0) == 0) { err = "formal plan cannot be sample_only or sample_ batch"; exit_code = 4; return false; }
    } else if (plan.phase == "pilot") {
        if (plan.sample_only || plan.batch_id.rfind("sample_", 0) == 0) { err = "pilot plan cannot be sample_only or sample_ batch"; exit_code = 4; return false; }
    } else {
        if (!plan.sample_only || plan.batch_id.rfind("sample_", 0) != 0) { err = "sample plan requires sample_only=true and batch_id starting sample_"; exit_code = 4; return false; }
    }
    long long v_runs = 0, v_warm = 0;
    if (!parse_int_json_field(pj, "runs_per_config", v_runs) ||
        !parse_int_json_field(pj, "warmup_per_config", v_warm) ||
        !parse_int_json_field(pj, "random_seed", plan.random_seed) ||
        !parse_int_json_field(pj, "timeout_ms", plan.timeout_ms)) {
        err = "plan missing/invalid runs_per_config/warmup_per_config/random_seed/timeout_ms"; exit_code = 4; return false;
    }
    plan.runs_per_config = static_cast<int>(v_runs);
    plan.warmup_per_config = static_cast<int>(v_warm);
    plan.thread_evidence = pj.get_bool("thread_evidence", false);
    if (plan.runs_per_config < 1 || plan.warmup_per_config < 0 || plan.timeout_ms <= 0) {
        err = "plan repeat/timeout values out of range"; exit_code = 4; return false;
    }

    // manifest + datasets
    std::string manifest_path = join_path_utf8(plan.plan_dir, plan.manifest_file);
    std::string manifest_text;
    if (!read_file_bytes(manifest_path, manifest_text)) { err = "cannot read manifest: " + manifest_path; exit_code = 3; return false; }
    Json mj;
    if (!Json::parse(manifest_text, mj, jerr)) { err = "manifest JSON parse error: " + jerr; exit_code = 4; return false; }
    if (!mj.is_object() || mj.get_string("schema_version", "") != kSchemaVersion) {
        err = "unsupported manifest schema_version"; exit_code = 5; return false;
    }
    const Json* mds = mj.find("datasets");
    if (!mds || !mds->is_array()) { err = "manifest missing datasets"; exit_code = 4; return false; }
    const Json* pds = pj.find("datasets");
    if (!pds || !pds->is_array() || pds->arr.empty()) { err = "plan missing datasets"; exit_code = 4; return false; }
    std::string manifest_dir = dirname_utf8(manifest_path);
    for (const auto& pd : pds->arr) {
        if (!pd.is_object()) { err = "plan dataset entry not object"; exit_code = 4; return false; }
        std::string dsid = pd.get_string("dataset_id", "");
        if (dsid.empty()) { err = "plan dataset missing dataset_id"; exit_code = 4; return false; }
        const Json* me = nullptr;
        for (const auto& d : mds->arr) if (d.is_object() && d.get_string("dataset_id", "") == dsid) { me = &d; break; }
        if (!me) { err = "dataset not found in manifest: " + dsid; exit_code = 4; return false; }
        BDataset b;
        b.dataset_id = dsid;
        b.data_type = me->get_string("data_type", "");
        b.file_sha256 = me->get_string("file_sha256", "");
        b.sample_only = me->get_bool("sample_only", false) || mj.get_bool("sample_only", false);
        if (plan.phase != "sample" && b.sample_only) { err = "pilot/formal plan cannot use sample_only dataset: " + dsid; exit_code = 4; return false; }
        if (plan.phase == "sample" && !b.sample_only) { err = "sample plan requires sample_only dataset: " + dsid; exit_code = 4; return false; }
        if (b.data_type != "plain" && b.data_type != "quoted" && b.data_type != "multiline") { err = "invalid data_type for " + dsid; exit_code = 4; return false; }
        long long msize = me->get_int("file_size_bytes", -1);
        std::string rel = me->get_string("path", "");
        if (rel.empty()) { err = "manifest dataset missing path: " + dsid; exit_code = 4; return false; }
        b.path = join_path_utf8(manifest_dir, rel);
        fs::path fp = path_from_utf8(b.path);
        std::error_code ec;
        if (!fs::exists(fp, ec) || !fs::is_regular_file(fp, ec)) { err = "dataset file missing: " + dsid; exit_code = 3; return false; }
        long long actual_size = static_cast<long long>(fs::file_size(fp, ec));
        bool sha_ok = false;
        std::string actual_sha = sha256_file_hex(b.path, &sha_ok);
        if (!sha_ok || actual_size != msize || actual_sha != b.file_sha256) {
            err = "dataset file fingerprint/size mismatch: " + dsid; exit_code = 4; return false;
        }
        b.file_size_bytes = actual_size;
        b.expected = expected_from_json(me->find("standard_answer"));
        if (!b.expected.present) { err = "pilot/formal plan dataset missing standard_answer: " + dsid; exit_code = 4; return false; }
        b.full = full_verify_file(b.path);
        if (!b.full.parsed) { err = "dataset full verification failed for " + dsid + ": " + b.full.error.message; exit_code = 4; return false; }
        std::string detail;
        bool stats_ok = csv_light_match(b.full.answer, b.expected.answer, &detail);
        bool hash_ok = (b.full.content_sha256 == b.expected.content_sha256);
        if (!stats_ok || !hash_ok) { err = "dataset content does not match manifest standard_answer: " + dsid; exit_code = 4; return false; }
        b.row_count = b.full.answer.row_count;
        b.column_count = b.full.answer.column_count;
        plan.datasets.push_back(b);
    }
    // configs
    const Json* pcs = pj.find("configs");
    if (!pcs || !pcs->is_array() || pcs->arr.empty()) { err = "plan missing configs"; exit_code = 4; return false; }
    std::map<std::string, int> cfg_index;
    std::set<std::string> cfg_keys;
    for (const auto& cj : pcs->arr) {
        if (!cj.is_object()) { err = "config entry not object"; exit_code = 4; return false; }
        Config c;
        c.config_id = cj.get_string("config_id", "");
        c.method = cj.get_string("method", "");
        c.mode = cj.get_string("mode", "");
        c.library = cj.get_string("library", "");
        c.library_version = cj.get_string("library_version", "");
        if (c.config_id.empty() || !is_valid_method(c.method) || c.mode.empty() || c.library.empty() || c.library_version.empty()) {
            err = "plan config missing required fields"; exit_code = 4; return false;
        }
        const Json* th = cj.find("threads_requested");
        const Json* ch = cj.find("chunk_rows");
        if (!th || !ch) { err = "plan config missing threads_requested/chunk_rows"; exit_code = 4; return false; }
        if (th->type == Json::Type::Int) c.threads_requested = static_cast<int>(th->ival);
        else if (!th->is_null()) { err = "invalid threads_requested in " + c.config_id; exit_code = 4; return false; }
        if (ch->type == Json::Type::Int) c.chunk_rows = static_cast<int>(ch->ival);
        else if (!ch->is_null()) { err = "invalid chunk_rows in " + c.config_id; exit_code = 4; return false; }
        const Json* fp = cj.find("fixed_params");
        if (!fp || !fp->is_object()) { err = "plan config missing fixed_params object: " + c.config_id; exit_code = 4; return false; }
        c.fixed_params_json = canonical_json(*fp);
        c.config_key = make_config_key(c);
        if (cj.get_string("config_key", "") != c.config_key) { err = "config_key mismatch for " + c.config_id; exit_code = 4; return false; }
        if (cfg_index.count(c.config_id) || cfg_keys.count(c.config_key)) { err = "duplicate config_id/config_key: " + c.config_id; exit_code = 4; return false; }
        Config resolved;
        std::string rerr;
        if (!resolve_config(c.method, c.config_id, std::nullopt, std::nullopt, resolved, rerr) || resolved.config_key != c.config_key) {
            err = "plan config not resolvable/consistent with registry: " + c.config_id + " (" + rerr + ")"; exit_code = 4; return false;
        }
        cfg_index[c.config_id] = static_cast<int>(plan.configs.size());
        cfg_keys.insert(c.config_key);
        plan.configs.push_back(c);
    }
    // cases
    const Json* pca = pj.find("cases");
    if (!pca || !pca->is_array() || pca->arr.empty()) { err = "plan missing cases"; exit_code = 4; return false; }
    std::map<std::string, int> ds_index;
    for (size_t i = 0; i < plan.datasets.size(); ++i) ds_index[plan.datasets[i].dataset_id] = static_cast<int>(i);
    std::set<std::pair<int, int>> seen_pairs;
    for (const auto& cj : pca->arr) {
        if (!cj.is_object()) { err = "case entry not object"; exit_code = 4; return false; }
        std::string dsid = cj.get_string("dataset_id", "");
        const Json* cids = cj.find("config_ids");
        if (!ds_index.count(dsid) || !cids || !cids->is_array() || cids->arr.empty()) { err = "invalid case entry or dataset " + dsid; exit_code = 4; return false; }
        for (const auto& cidj : cids->arr) {
            if (!cidj.is_string()) { err = "config_id in case must be string"; exit_code = 4; return false; }
            auto ci = cfg_index.find(cidj.sval);
            if (ci == cfg_index.end()) { err = "case references unknown config_id: " + cidj.sval; exit_code = 4; return false; }
            int di = ds_index[dsid];
            int cii = ci->second;
            if (!seen_pairs.insert({di, cii}).second) { err = "duplicate case " + dsid + "/" + cidj.sval; exit_code = 4; return false; }
            BCase bc;
            bc.dataset_idx = di; bc.config_idx = cii; bc.case_no = static_cast<int>(plan.cases.size());
            bc.dataset_id = dsid; bc.config_id = cidj.sval;
            plan.cases.push_back(bc);
        }
    }
    // items schedule (deterministic interleave)
    const int ncases = static_cast<int>(plan.cases.size());
    std::string phase_tag = plan.phase == "formal" ? "f" : (plan.phase == "pilot" ? "p" : "s");
    for (int r = 1; r <= plan.warmup_per_config; ++r) {
        std::vector<int> order(ncases);
        for (int i = 0; i < ncases; ++i) order[i] = i;
        uint64_t seed = splitmix64(static_cast<uint64_t>(plan.random_seed) ^ fnv1a("warmup") ^ (static_cast<uint64_t>(r) * 0x9e3779b97f4a7c15ull));
        deterministic_shuffle(order, seed);
        for (int ci : order) {
            BItem it;
            it.case_idx = ci; it.phase = "warmup"; it.repeat_index = r;
            it.run_id = plan.batch_id + "_w" + pad_num(r, 2) + "_c" + pad_num(plan.cases[ci].case_no, 3);
            plan.items.push_back(it);
        }
    }
    for (int r = 1; r <= plan.runs_per_config; ++r) {
        std::vector<int> order(ncases);
        for (int i = 0; i < ncases; ++i) order[i] = i;
        uint64_t seed = splitmix64(static_cast<uint64_t>(plan.random_seed) ^ fnv1a(plan.phase) ^ (static_cast<uint64_t>(r) * 0x9e3779b97f4a7c15ull));
        deterministic_shuffle(order, seed);
        for (int ci : order) {
            BItem it;
            it.case_idx = ci; it.phase = plan.phase; it.repeat_index = r;
            it.run_id = plan.batch_id + "_" + phase_tag + pad_num(r, 2) + "_c" + pad_num(plan.cases[ci].case_no, 3);
            plan.items.push_back(it);
        }
    }
    std::set<std::string> run_ids;
    for (const auto& it : plan.items) {
        if (it.run_id.size() > 55 || !run_ids.insert(it.run_id).second) {
            err = "generated run_id too long or duplicated: " + it.run_id; exit_code = 4; return false;
        }
    }
    return true;
}

std::string item_key(const BItem& it, const BPlan& plan) {
    const BCase& c = plan.cases[it.case_idx];
    return it.phase + "|" + std::to_string(it.repeat_index) + "|" + c.dataset_id + "|" + c.config_id;
}

std::string rec_key(const RunRecord& r) {
    return r.phase + "|" + std::to_string(r.repeat_index) + "|" + r.dataset_id + "|" + r.config_id;
}

std::optional<int> default_threads_actual_for(const Config& cfg) {
    if (cfg.method == "A" || cfg.method == "B" || cfg.method == "D") return 1;
    return std::nullopt;
}

// ---------- worker execution ----------
struct WorkerOutcome {
    bool ok = false;
    ErrorInfo error;
    Answer answer;
    double elapsed_ms = 0.0;
    double total_ms = 0.0;
    long long baseline_ws_bytes = -1;
    long long peak_ws_bytes = -1;
    std::optional<int> threads_actual;
    int library_parse_worker_count = -1;
    long long library_speculative_chunks = -1;
    long long library_chunk_size = -1;
    int library_threading = -1;
    ThreadObservation observation;
};

bool parse_worker_json(const Json& j, WorkerOutcome& out, std::string& err) {
    if (!j.is_object()) { err = "worker JSON is not object"; return false; }
    if (!j.get_bool("ok", false)) {
        const Json* e = j.find("error");
        std::string code = (e && e->is_object()) ? e->get_string("code", "E_INTERNAL") : "E_INTERNAL";
        std::string msg = (e && e->is_object()) ? e->get_string("message", "worker reported failure") : "worker reported failure";
        out.ok = false;
        out.error = ErrorInfo::make(code, msg);
        return true;
    }
    auto need_int = [&](const char* key, long long& val) -> bool {
        const Json* p = j.find(key);
        if (!p || !p->is_number()) return false;
        val = p->type == Json::Type::Int ? p->ival : static_cast<long long>(p->dval);
        return true;
    };
    long long rc, cc, sum, base, peak;
    if (!need_int("row_count", rc) || !need_int("column_count", cc) || !need_int("sum", sum) ||
        !need_int("baseline_ws_bytes", base) || !need_int("peak_ws_bytes", peak)) {
        err = "worker JSON missing numeric result fields"; return false;
    }
    if (base < 0 || peak < 0) { out.ok = false; out.error = ErrorInfo::make("E_MEMORY_MONITOR", "invalid working set report"); return true; }
    const Json* el = j.find("elapsed_ms");
    if (!el || !el->is_number()) { err = "worker JSON missing elapsed_ms"; return false; }
    out.elapsed_ms = el->type == Json::Type::Int ? static_cast<double>(el->ival) : el->dval;
    out.answer.row_count = rc;
    out.answer.column_count = cc;
    out.answer.sum = sum;
    const Json* mn = j.find("min");
    const Json* mx = j.find("max");
    const Json* mean = j.find("mean");
    if (mn && mn->is_number()) out.answer.min = mn->type == Json::Type::Int ? mn->ival : static_cast<long long>(mn->dval);
    if (mx && mx->is_number()) out.answer.max = mx->type == Json::Type::Int ? mx->ival : static_cast<long long>(mx->dval);
    if (mean && mean->is_number()) out.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
    out.baseline_ws_bytes = base;
    out.peak_ws_bytes = peak;
    const Json* ta = j.find("threads_actual");
    if (ta && ta->type == Json::Type::Int) out.threads_actual = static_cast<int>(ta->ival);
    auto opt_ll = [&](const char* key, long long& dst) {
        const Json* p = j.find(key);
        if (p && p->type == Json::Type::Int) dst = p->ival;
    };
    long long tmp = -1;
    opt_ll("library_parse_worker_count", tmp); out.library_parse_worker_count = static_cast<int>(tmp);
    tmp = -1; opt_ll("library_speculative_chunks", tmp); out.library_speculative_chunks = tmp;
    tmp = -1; opt_ll("library_chunk_size", tmp); out.library_chunk_size = tmp;
    tmp = -1; opt_ll("library_threading", tmp); out.library_threading = static_cast<int>(tmp);
    out.ok = true;
    return true;
}

WorkerOutcome execute_worker(const BPlan& plan, const Config& cfg, const BDataset& ds,
                             const std::string& out_dir, const std::string& run_id,
                             const std::string& exe_path, const std::string& py_worker) {
    WorkerOutcome out;
    if (cfg.method == "A" || cfg.method == "B" || cfg.method == "C") {
        std::string result_path = join_path_utf8(out_dir, "_worker_result_" + run_id + ".json");
        fs::path rp = path_from_utf8(result_path);
        std::error_code ec;
        fs::remove(rp, ec);
        std::vector<std::string> args = {exe_path, "worker", "--method", cfg.method,
                                         "--config-id", cfg.config_id, "--input", ds.path, "--result", result_path};
        ChildProcessResult child = run_child_capture_args_timed_observed(args, plan.timeout_ms, plan.thread_evidence);
        out.observation = child.observation;
        out.total_ms = child.wall_ms;
        if (!child.started) { out.ok = false; out.error = ErrorInfo::make("E_CHILD_EXIT", child.launch_error.empty() ? "worker launch failed" : child.launch_error); return out; }
        if (child.timed_out) { out.ok = false; out.error = ErrorInfo::make("E_TIMEOUT", "worker timed out after " + std::to_string(plan.timeout_ms) + " ms"); return out; }
        std::string text;
        if (!read_file_bytes(result_path, text)) {
            out.ok = false;
            std::string msg = "worker exited " + std::to_string(child.exit_code) + " without result";
            if (!child.stderr_text.empty()) msg += ": " + child.stderr_text.substr(0, 160);
            out.error = ErrorInfo::make("E_CHILD_EXIT", msg);
            return out;
        }
        fs::remove(rp, ec);
        Json j; std::string jerr;
        if (!Json::parse(text, j, jerr)) { out.ok = false; out.error = ErrorInfo::make("E_CHILD_EXIT", "worker result JSON parse error: " + jerr); return out; }
        std::string perr;
        if (!parse_worker_json(j, out, perr)) { out.ok = false; out.error = ErrorInfo::make("E_CHILD_EXIT", perr); return out; }
        return out;
    }
    // D/E/F python worker
    if (py_worker.empty()) { out.ok = false; out.error = ErrorInfo::make("E_IO", "python_worker.py not found"); return out; }
    const char* envpy = std::getenv("CSVBENCH_PYTHON");
    std::string py = (envpy && *envpy) ? envpy : "python";
    std::vector<std::string> args = {py, py_worker, "--method", cfg.method, "--input", ds.path};
    if (cfg.chunk_rows) { args.push_back("--chunk-rows"); args.push_back(std::to_string(*cfg.chunk_rows)); }
    ChildProcessResult child = run_child_capture_args_timed_observed(args, plan.timeout_ms, plan.thread_evidence);
    out.observation = child.observation;
    out.total_ms = child.wall_ms;
    if (!child.started) { out.ok = false; out.error = ErrorInfo::make("E_CHILD_EXIT", child.launch_error.empty() ? "python launch failed" : child.launch_error); return out; }
    if (child.timed_out) { out.ok = false; out.error = ErrorInfo::make("E_TIMEOUT", "python worker timed out after " + std::to_string(plan.timeout_ms) + " ms"); return out; }
    std::string payload = child.stdout_text;
    while (!payload.empty() && (payload.back() == '\n' || payload.back() == '\r' || payload.back() == ' ')) payload.pop_back();
    size_t nl = payload.find_last_of('\n');
    if (nl != std::string::npos) payload = payload.substr(nl + 1);
    Json j; std::string jerr;
    if (payload.empty() || !Json::parse(payload, j, jerr)) {
        out.ok = false;
        std::string msg = "python worker no valid JSON (exit=" + std::to_string(child.exit_code) + ")";
        if (!child.stderr_text.empty()) msg += ": " + child.stderr_text.substr(0, 160);
        out.error = ErrorInfo::make("E_CHILD_EXIT", msg);
        return out;
    }
    std::string perr;
    if (!parse_worker_json(j, out, perr)) { out.ok = false; out.error = ErrorInfo::make("E_CHILD_EXIT", perr); return out; }
    if (out.ok && cfg.method == "D" && !out.threads_actual) out.threads_actual = 1;
    return out;
}

// ---------- checks builder ----------
struct CheckRow {
    std::string check_id, check_scope, batch_id, environment_id, phase, run_id, dataset_id, file_sha256, method, config_id, check_type;
    std::optional<long long> expected_row_count, expected_column_count, expected_sum, expected_min, expected_max;
    std::optional<double> expected_mean;
    std::string expected_content_sha256;
    std::optional<long long> actual_row_count, actual_column_count, actual_sum, actual_min, actual_max;
    std::optional<double> actual_mean;
    std::string actual_content_sha256;
    std::string result, error_code, error_message;
    bool valid = false;
};

void fill_expected(CheckRow& c, const ExpectedAnswer& e) {
    if (!e.present) return;
    c.expected_row_count = e.answer.row_count;
    c.expected_column_count = e.answer.column_count;
    c.expected_sum = e.answer.sum;
    c.expected_min = e.answer.min;
    c.expected_max = e.answer.max;
    c.expected_mean = e.answer.mean;
}

void fill_actual(CheckRow& c, const Answer& a) {
    c.actual_row_count = a.row_count;
    c.actual_column_count = a.column_count;
    c.actual_sum = a.sum;
    c.actual_min = a.min;
    c.actual_max = a.max;
    c.actual_mean = a.mean;
}

std::string check_row_to_csv(const CheckRow& c) {
    std::vector<std::string> vals = {
        c.check_id, c.check_scope, c.batch_id, c.environment_id, c.phase, c.run_id, c.dataset_id, c.file_sha256,
        c.method, c.config_id, c.check_type,
        opt_int(c.expected_row_count), opt_int(c.expected_column_count), opt_int(c.expected_sum),
        opt_int(c.expected_min), opt_int(c.expected_max), opt_num6(c.expected_mean), c.expected_content_sha256,
        opt_int(c.actual_row_count), opt_int(c.actual_column_count), opt_int(c.actual_sum),
        opt_int(c.actual_min), opt_int(c.actual_max), opt_num6(c.actual_mean), c.actual_content_sha256,
        c.result, c.valid ? "true" : "false", c.error_code, c.error_message,
    };
    std::string line;
    for (size_t i = 0; i < vals.size(); ++i) { if (i) line.push_back(','); line += json_escape_csv(vals[i]); }
    line.push_back('\n');
    return line;
}

struct MethodFullCheck {
    bool computed = false;
    bool unsupported = false;
    bool ok = false;
    ErrorInfo error;
    Answer answer;
    std::string content_sha256;
};

std::string build_dataset_checks_csv(const BPlan& plan) {
    const std::vector<std::string> cols = {
        "dataset_id", "file_sha256", "file_size_bytes", "data_type", "result", "valid",
        "parsed_row_count", "parsed_column_count", "parsed_sum", "parsed_min", "parsed_max", "parsed_mean",
        "actual_content_sha256", "expected_row_count", "expected_column_count", "expected_sum",
        "expected_min", "expected_max", "expected_mean", "expected_content_sha256", "error_code", "error_message"};
    std::string out;
    for (size_t i = 0; i < cols.size(); ++i) { if (i) out.push_back(','); out += cols[i]; }
    out.push_back('\n');
    for (const auto& ds : plan.datasets) {
        std::string result;
        bool valid = false;
        std::string ecode, emsg;
        std::optional<long long> pr, pc, ps, pmn, pmx;
        std::optional<double> pmean;
        std::string actual_hash;
        if (!ds.full.parsed) {
            result = "failed";
            ecode = ds.full.error.present ? ds.full.error.code : "E_INTERNAL";
            emsg = ds.full.error.present ? ds.full.error.message : "reference validation failed";
        } else {
            pr = ds.full.answer.row_count; pc = ds.full.answer.column_count; ps = ds.full.answer.sum;
            pmn = ds.full.answer.min; pmx = ds.full.answer.max; pmean = ds.full.answer.mean;
            actual_hash = ds.full.content_sha256;
            if (!ds.expected.present) {
                result = "unverified";
            } else {
                std::string detail;
                bool stats_match = csv_light_match(ds.full.answer, ds.expected.answer, &detail);
                bool hash_match = (ds.full.content_sha256 == ds.expected.content_sha256);
                if (stats_match && hash_match) { result = "ok"; valid = true; }
                else {
                    result = "mismatch";
                    ecode = "E_MISMATCH";
                    emsg = hash_match ? (detail.empty() ? "stats mismatch" : detail) : "content_sha256 mismatch";
                }
            }
        }
        std::vector<std::string> vals = {
            ds.dataset_id, ds.file_sha256, std::to_string(ds.file_size_bytes), ds.data_type, result,
            valid ? "true" : "false",
            opt_int(pr), opt_int(pc), opt_int(ps), opt_int(pmn), opt_int(pmx), opt_num6(pmean), actual_hash,
            ds.expected.present ? std::to_string(ds.expected.answer.row_count) : "",
            ds.expected.present ? std::to_string(ds.expected.answer.column_count) : "",
            ds.expected.present ? std::to_string(ds.expected.answer.sum) : "",
            ds.expected.present ? opt_int(ds.expected.answer.min) : "",
            ds.expected.present ? opt_int(ds.expected.answer.max) : "",
            ds.expected.present ? opt_num6(ds.expected.answer.mean) : "",
            ds.expected.content_sha256, ecode, emsg};
        std::string line;
        for (size_t i = 0; i < vals.size(); ++i) { if (i) line.push_back(','); line += json_escape_csv(vals[i]); }
        line.push_back('\n');
        out += line;
    }
    return out;
}

std::string build_checks_csv(const BPlan& plan, const std::string& env_id, const std::vector<RunRecord>& records,
                             const std::vector<MethodFullCheck>& full_checks) {
    std::string out;
    const auto& cols = check_columns();
    for (size_t i = 0; i < cols.size(); ++i) { if (i) out.push_back(','); out += cols[i]; }
    out.push_back('\n');
    std::map<std::string, const BDataset*> dsmap;
    for (const auto& d : plan.datasets) dsmap[d.dataset_id] = &d;
    for (const auto& r : records) {
        CheckRow c;
        c.check_id = r.check_id ? *r.check_id : ("chk_run_" + r.run_id);
        c.check_scope = "run";
        c.batch_id = r.batch_id;
        c.environment_id = r.environment_id;
        c.phase = r.phase;
        c.run_id = r.run_id;
        c.dataset_id = r.dataset_id;
        c.file_sha256 = r.file_sha256;
        c.method = r.method;
        c.config_id = r.config_id;
        c.check_type = "light";
        auto it = dsmap.find(r.dataset_id);
        if (it != dsmap.end()) fill_expected(c, it->second->expected);
        if (r.status == "ok" || r.status == "mismatch") {
            Answer a;
            a.row_count = r.row_count.value_or(0);
            a.column_count = r.column_count.value_or(0);
            a.sum = r.sum.value_or(0);
            if (r.min) a.min = *r.min;
            if (r.max) a.max = *r.max;
            if (r.mean) a.mean = *r.mean;
            fill_actual(c, a);
        }
        c.result = r.status;
        c.valid = r.valid;
        if (r.error.present) { c.error_code = r.error.code; c.error_message = r.error.message; }
        out += check_row_to_csv(c);
    }
    // Independent per-method full verification binding rows (each method's own parser path).
    for (size_t ci = 0; ci < plan.cases.size(); ++ci) {
        const BCase& bc = plan.cases[ci];
        const BDataset& ds = plan.datasets[bc.dataset_idx];
        const Config& cfg = plan.configs[bc.config_idx];
        CheckRow c;
        c.check_id = "chk_full_" + plan.batch_id + "_" + pad_num(bc.case_no, 3);
        c.check_scope = "binding";
        c.batch_id = plan.batch_id;
        c.environment_id = env_id;
        c.phase = plan.phase;
        c.run_id = "";
        c.dataset_id = ds.dataset_id;
        c.file_sha256 = ds.file_sha256;
        c.method = cfg.method;
        c.config_id = cfg.config_id;
        c.check_type = "full";
        fill_expected(c, ds.expected);
        c.expected_content_sha256 = ds.expected.content_sha256;
        MethodFullCheck fc;
        if (ci < full_checks.size()) fc = full_checks[ci];
        if (!fc.computed) {
            c.result = "failed";
            c.valid = false;
            c.error_code = "E_INTERNAL";
            c.error_message = "per-method full verification result missing";
        } else if (fc.unsupported) {
            c.result = "unsupported";
            c.valid = false;
            c.error_code = fc.error.present ? fc.error.code : "E_UNSUPPORTED_FORMAT";
            c.error_message = fc.error.present ? fc.error.message : "method does not support this input format";
        } else if (!fc.ok) {
            c.result = "failed";
            c.valid = false;
            c.error_code = fc.error.present ? fc.error.code : "E_INTERNAL";
            c.error_message = fc.error.present ? fc.error.message : "per-method full verification failed";
        } else {
            fill_actual(c, fc.answer);
            c.actual_content_sha256 = fc.content_sha256;
            if (!ds.expected.present) {
                c.result = "unverified";
                c.valid = false;
            } else {
                std::string detail;
                bool stats_match = csv_light_match(fc.answer, ds.expected.answer, &detail);
                bool hash_match = (fc.content_sha256 == ds.expected.content_sha256);
                if (stats_match && hash_match) {
                    c.result = "ok";
                    c.valid = true;
                } else {
                    c.result = "mismatch";
                    c.valid = false;
                    c.error_code = "E_MISMATCH";
                    c.error_message = hash_match ? (detail.empty() ? "stats mismatch" : detail) : "content_sha256 mismatch";
                }
            }
        }
        out += check_row_to_csv(c);
    }
    return out;
}

void emit_event(const std::string& batch_id, const std::string& phase, const std::string& run_id,
                const std::string& event, const std::string& method, const std::optional<std::string>& stage,
                const std::optional<std::string>& status, const std::optional<bool>& valid,
                const std::string& code, const std::string& msg) {
    Json e = Json::object();
    e.set("schema_version", Json::string(kSchemaVersion));
    e.set("batch_id", Json::string(batch_id));
    e.set("phase", Json::string(phase));
    e.set("run_id", Json::string(run_id));
    e.set("event", Json::string(event));
    e.set("method", Json::string(method));
    e.set("timestamp_utc", Json::string(now_utc_iso()));
    e.set("stage", stage ? Json::string(*stage) : Json::null());
    e.set("status", status ? Json::string(*status) : Json::null());
    e.set("valid", valid ? Json::boolean(*valid) : Json::null());
    e.set("error_code", code.empty() ? Json::null() : Json::string(code));
    e.set("message", msg.empty() ? Json::null() : Json::string(msg));
    std::cout << e.dump(false) << "\n" << std::flush;
}

std::string make_timestamp_digits() {
    std::time_t t = std::time(nullptr);
    std::tm tm{};
    gmtime_s(&tm, &t);
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y%m%dT%H%M%SZ", &tm);
    return std::string(buf);
}

bool load_method_full_cache(const std::string& path, const BPlan& plan, std::vector<MethodFullCheck>& out) {
    std::string text;
    if (!read_file_bytes(path, text)) return false;
    Json arr;
    std::string jerr;
    if (!Json::parse(text, arr, jerr) || !arr.is_object()) return false;
    const Json* items = arr.find("cases");
    if (!items || !items->is_array() || items->arr.size() != plan.cases.size()) return false;
    std::vector<MethodFullCheck> tmp;
    for (size_t i = 0; i < plan.cases.size(); ++i) {
        const Json& e = items->arr[i];
        if (!e.is_object()) return false;
        const BCase& bc = plan.cases[i];
        const BDataset& ds = plan.datasets[bc.dataset_idx];
        const Config& cfg = plan.configs[bc.config_idx];
        if (e.get_string("dataset_id", "") != ds.dataset_id || e.get_string("config_id", "") != cfg.config_id ||
            e.get_string("file_sha256", "") != ds.file_sha256) return false;
        MethodFullCheck m;
        m.computed = e.get_bool("computed", false);
        m.unsupported = e.get_bool("unsupported", false);
        m.ok = e.get_bool("ok", false);
        m.content_sha256 = e.get_string("content_sha256", "");
        const Json* er = e.find("error");
        if (er && er->is_object() && er->has("code")) m.error = ErrorInfo::make(er->get_string("code"), er->get_string("message", ""));
        if (m.ok) {
            m.answer.row_count = e.get_int("row_count", 0);
            m.answer.column_count = e.get_int("column_count", 0);
            m.answer.sum = e.get_int("sum", 0);
            auto opt_ll = [&](const char* k, std::optional<long long>& dst) {
                const Json* p = e.find(k);
                if (p && p->is_number()) dst = p->type == Json::Type::Int ? p->ival : static_cast<long long>(p->dval);
            };
            opt_ll("min", m.answer.min); opt_ll("max", m.answer.max);
            const Json* mean = e.find("mean");
            if (mean && mean->is_number()) m.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
        }
        tmp.push_back(m);
    }
    out = std::move(tmp);
    return true;
}

void save_method_full_cache(const std::string& path, const BPlan& plan, const std::vector<MethodFullCheck>& checks) {
    Json root = Json::object();
    root.set("schema_version", Json::string(kSchemaVersion));
    root.set("batch_id", Json::string(plan.batch_id));
    Json arr = Json::array();
    for (size_t i = 0; i < plan.cases.size(); ++i) {
        const BCase& bc = plan.cases[i];
        const BDataset& ds = plan.datasets[bc.dataset_idx];
        const Config& cfg = plan.configs[bc.config_idx];
        Json e = Json::object();
        e.set("case_no", Json::integer(bc.case_no));
        e.set("dataset_id", Json::string(ds.dataset_id));
        e.set("config_id", Json::string(cfg.config_id));
        e.set("method", Json::string(cfg.method));
        e.set("file_sha256", Json::string(ds.file_sha256));
        const MethodFullCheck& m = i < checks.size() ? checks[i] : MethodFullCheck();
        e.set("computed", Json::boolean(m.computed));
        e.set("unsupported", Json::boolean(m.unsupported));
        e.set("ok", Json::boolean(m.ok));
        e.set("content_sha256", m.content_sha256.empty() ? Json::null() : Json::string(m.content_sha256));
        if (m.ok) {
            e.set("row_count", Json::integer(m.answer.row_count));
            e.set("column_count", Json::integer(m.answer.column_count));
            e.set("sum", Json::integer(m.answer.sum));
            e.set("min", m.answer.min ? Json::integer(*m.answer.min) : Json::null());
            e.set("max", m.answer.max ? Json::integer(*m.answer.max) : Json::null());
            e.set("mean", m.answer.mean ? Json::number(*m.answer.mean) : Json::null());
        }
        if (m.error.present) {
            Json er = Json::object();
            er.set("code", Json::string(m.error.code));
            er.set("message", Json::string(m.error.message));
            e.set("error", er);
        } else e.set("error", Json::null());
        arr.push(e);
    }
    root.set("cases", arr);
    write_text(path_from_utf8(path), root.dump(true) + "\n");
}

void compute_method_full_checks(const BPlan& plan, const std::string& out_dir, const std::string& exe_path,
                                std::vector<MethodFullCheck>& checks) {
    checks.assign(plan.cases.size(), MethodFullCheck());
    const long long full_timeout_ms = 1800000;
    for (size_t ci = 0; ci < plan.cases.size(); ++ci) {
        const BCase& bc = plan.cases[ci];
        const BDataset& ds = plan.datasets[bc.dataset_idx];
        const Config& cfg = plan.configs[bc.config_idx];
        MethodFullCheck m;
        m.computed = true;
        std::string result_path = join_path_utf8(out_dir, "_full_worker_" + pad_num(bc.case_no, 3) + ".json");
        std::error_code ec;
        fs::remove(path_from_utf8(result_path), ec);
        std::vector<std::string> args = {exe_path, "worker", "--full-verify", "--method", cfg.method,
                                         "--config-id", cfg.config_id, "--input", ds.path, "--result", result_path};
        ChildProcessResult child = run_child_capture_args_timed(args, full_timeout_ms);
        std::string text;
        if (!child.started) {
            m.ok = false; m.error = ErrorInfo::make("E_CHILD_EXIT", "full-verify worker launch failed");
        } else if (child.timed_out) {
            m.ok = false; m.error = ErrorInfo::make("E_TIMEOUT", "full-verify worker timed out");
        } else if (!read_file_bytes(result_path, text)) {
            m.ok = false; m.error = ErrorInfo::make("E_CHILD_EXIT", "full-verify worker produced no result");
        } else {
            fs::remove(path_from_utf8(result_path), ec);
            Json j; std::string jerr;
            if (!Json::parse(text, j, jerr) || !j.is_object()) {
                m.ok = false; m.error = ErrorInfo::make("E_CHILD_EXIT", "full-verify result JSON parse error");
            } else if (j.get_bool("ok", false)) {
                m.ok = true;
                m.answer.row_count = j.get_int("row_count", 0);
                m.answer.column_count = j.get_int("column_count", 0);
                m.answer.sum = j.get_int("sum", 0);
                const Json* mn = j.find("min"); const Json* mx = j.find("max"); const Json* mean = j.find("mean");
                if (mn && mn->is_number()) m.answer.min = mn->type == Json::Type::Int ? mn->ival : static_cast<long long>(mn->dval);
                if (mx && mx->is_number()) m.answer.max = mx->type == Json::Type::Int ? mx->ival : static_cast<long long>(mx->dval);
                if (mean && mean->is_number()) m.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
                m.content_sha256 = j.get_string("content_sha256", "");
                if (m.content_sha256.size() != 64) {
                    m.ok = false; m.error = ErrorInfo::make("E_INTERNAL", "full-verify result missing content_sha256");
                }
            } else {
                m.unsupported = j.get_bool("unsupported", false);
                const Json* er = j.find("error");
                std::string code = (er && er->is_object()) ? er->get_string("code", "E_INTERNAL") : "E_INTERNAL";
                std::string msg = (er && er->is_object()) ? er->get_string("message", "full-verify failed") : "full-verify failed";
                m.error = ErrorInfo::make(code, msg);
            }
        }
        checks[ci] = m;
    }
}

} // namespace

// ---------- commands ----------
int cmd_environment(const std::map<std::string, std::string>& opts) {
    long long seed = 20261220;
    auto it = opts.find("seed");
    if (it != opts.end()) {
        if (!parse_strict_int64(it->second, seed)) { std::cerr << "invalid --seed\n"; return 2; }
    }
    EnvironmentInfo env = capture_environment(static_cast<int>(seed));
    std::string text = env.json.dump(true) + "\n";
    auto oit = opts.find("out");
    if (oit != opts.end()) {
        if (!write_text(path_from_utf8(oit->second), text)) { std::cerr << "cannot write environment file\n"; return 3; }
    }
    std::cout << text << std::flush;
    return 0;
}

int cmd_worker(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k); return it == opts.end() ? std::string() : it->second;
    };
    std::string method = get("method"), config_id = get("config-id"), input = get("input"), result_path = get("result");
    if (method.empty() || config_id.empty() || input.empty() || result_path.empty()) {
        std::cerr << "worker requires --method --config-id --input --result\n";
        return 2;
    }
    Config cfg;
    std::string rerr;
    if (!resolve_config(method, config_id, std::nullopt, std::nullopt, cfg, rerr)) {
        Json j = Json::object();
        j.set("ok", Json::boolean(false));
        Json e = Json::object(); e.set("code", Json::string("E_INTERNAL")); e.set("message", Json::string(rerr));
        j.set("error", e);
        write_text(path_from_utf8(result_path), j.dump(false) + "\n");
        return 1;
    }
    bool full_verify = get("full-verify") == "true";
    if (full_verify) {
        TargetFullResult fr = full_verify_target(cfg, input);
        Json j = Json::object();
        j.set("ok", Json::boolean(fr.ok));
        j.set("unsupported", Json::boolean(fr.unsupported));
        if (fr.ok) {
            j.set("row_count", Json::integer(fr.answer.row_count));
            j.set("column_count", Json::integer(fr.answer.column_count));
            j.set("sum", Json::integer(fr.answer.sum));
            j.set("min", fr.answer.min ? Json::integer(*fr.answer.min) : Json::null());
            j.set("max", fr.answer.max ? Json::integer(*fr.answer.max) : Json::null());
            j.set("mean", fr.answer.mean ? Json::number(*fr.answer.mean) : Json::null());
            j.set("content_sha256", Json::string(fr.content_sha256));
            j.set("error", Json::null());
        } else {
            Json e = Json::object();
            e.set("code", Json::string(fr.error.present ? fr.error.code : "E_INTERNAL"));
            e.set("message", Json::string(fr.error.present ? fr.error.message : "full verification failed"));
            j.set("error", e);
        }
        if (!write_text(path_from_utf8(result_path), j.dump(false) + "\n")) {
            std::cerr << "worker cannot write full-verify result file\n";
            return 3;
        }
        return fr.ok ? 0 : 1;
    }
    auto target = make_target(cfg);
    TargetResult res;
    if (!target) { res.error = ErrorInfo::make("E_INTERNAL", "no target"); }
    else res = target->run(cfg, input);
    Json j = Json::object();
    if (res.ok && (res.baseline_ws_bytes < 0 || res.peak_ws_bytes < 0)) {
        res.ok = false;
        res.error = ErrorInfo::make("E_MEMORY_MONITOR", "working set reading failed");
    }
    if (res.ok) {
        j.set("ok", Json::boolean(true));
        j.set("row_count", Json::integer(res.answer.row_count));
        j.set("column_count", Json::integer(res.answer.column_count));
        j.set("sum", Json::integer(res.answer.sum));
        j.set("min", res.answer.min ? Json::integer(*res.answer.min) : Json::null());
        j.set("max", res.answer.max ? Json::integer(*res.answer.max) : Json::null());
        j.set("mean", res.answer.mean ? Json::number(*res.answer.mean) : Json::null());
        j.set("elapsed_ms", Json::number(res.elapsed_ms));
        j.set("baseline_ws_bytes", Json::integer(res.baseline_ws_bytes));
        j.set("peak_ws_bytes", Json::integer(res.peak_ws_bytes));
        j.set("threads_actual", res.threads_actual ? Json::integer(*res.threads_actual) : Json::null());
        j.set("library_parse_worker_count", res.library_parse_worker_count >= 0 ? Json::integer(res.library_parse_worker_count) : Json::null());
        j.set("library_speculative_chunks", res.library_speculative_chunks >= 0 ? Json::integer(res.library_speculative_chunks) : Json::null());
        j.set("library_chunk_size", res.library_chunk_size >= 0 ? Json::integer(res.library_chunk_size) : Json::null());
        j.set("library_threading", res.library_threading >= 0 ? Json::integer(res.library_threading) : Json::null());
    } else {
        j.set("ok", Json::boolean(false));
        Json e = Json::object();
        e.set("code", Json::string(res.error.present ? res.error.code : "E_INTERNAL"));
        e.set("message", Json::string(res.error.present ? res.error.message : "worker failed"));
        j.set("error", e);
    }
    if (!write_text(path_from_utf8(result_path), j.dump(false) + "\n")) {
        std::cerr << "worker cannot write result file\n";
        return 3;
    }
    return res.ok ? 0 : 1;
}

int cmd_run_batch(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k); return it == opts.end() ? std::string() : it->second;
    };
    std::string plan_path = get("plan"), out_dir = get("out");
    if (plan_path.empty() || out_dir.empty()) {
        std::cerr << "run-batch requires --plan <batch_plan.json> --out <dir>\n";
        return 2;
    }
    bool resume = opts.count("resume") > 0 && opts.at("resume") == "true";
    bool allow_formal = opts.count("allow-formal") > 0 && opts.at("allow-formal") == "true";
    BPlan plan;
    std::string err;
    int exit_code = 0;
    if (!load_plan(plan_path, allow_formal, plan, err, exit_code)) { std::cerr << err << "\n"; return exit_code; }

    EnvironmentInfo env = capture_environment(static_cast<int>(plan.random_seed));
    std::string resolved_env = env.environment_id;
    if (!plan.declared_env_id.empty() && plan.declared_env_id != "auto") {
        if (plan.declared_env_id != resolved_env) {
            std::cerr << "environment_id mismatch: plan says " << plan.declared_env_id << " but captured " << resolved_env
                      << " (environment changed; create a new plan/batch)\n";
            return 4;
        }
    }
    fs::path out_fs = path_from_utf8(out_dir);
    fs::path runs_fs = out_fs / "runs.jsonl";
    std::error_code ec;
    fs::create_directories(out_fs, ec);
    if (ec) { std::cerr << "cannot create output directory\n"; return 3; }

    if (fs::exists(runs_fs, ec) && !resume) {
        std::cerr << "output already contains runs.jsonl; use --resume or a new output directory\n";
        return 3;
    }
    // Load existing records on resume
    std::vector<RunRecord> existing;
    std::map<std::string, std::string> existing_keys;
    std::set<std::string> existing_ids;
    if (resume && fs::exists(runs_fs, ec)) {
        if (!read_runs_file(runs_fs.string(), existing, err, exit_code)) { std::cerr << err << "\n"; return exit_code; }
        std::set<std::string> planned_keys;
        for (const auto& it : plan.items) planned_keys.insert(item_key(it, plan));
        for (const auto& r : existing) {
            if (r.batch_id != plan.batch_id) { std::cerr << "existing runs belong to another batch: " + r.batch_id + "\n"; return 4; }
            if (r.environment_id != resolved_env) { std::cerr << "existing records environment_id mismatch\n"; return 4; }
            std::string k = rec_key(r);
            if (!planned_keys.count(k)) { std::cerr << "existing record not in plan: " + r.run_id + "\n"; return 4; }
            if (existing_keys.count(k)) { std::cerr << "duplicate planned item in existing runs: " + k + "\n"; return 6; }
            existing_keys[k] = r.run_id;
            existing_ids.insert(r.run_id);
        }
    }
    // environment.json / batch_plan.json
    fs::path env_path = out_fs / "environment.json";
    if (!fs::exists(env_path, ec)) {
        if (!write_text(env_path, env.json.dump(true) + "\n")) { std::cerr << "cannot write environment.json\n"; return 3; }
    } else {
        std::string etext;
        if (!read_file_bytes(env_path.string(), etext)) { std::cerr << "cannot read existing environment.json\n"; return 3; }
        Json ej; std::string jerr;
        if (!Json::parse(etext, ej, jerr) || !ej.is_object() || ej.get_string("environment_id", "") != resolved_env) {
            std::cerr << "existing environment.json incompatible with current captured environment\n"; return 4;
        }
    }
    fs::path plan_copy = out_fs / "batch_plan.json";
    if (!fs::exists(plan_copy, ec)) {
        if (!write_text(plan_copy, plan.raw_text)) { std::cerr << "cannot write batch_plan.json copy\n"; return 3; }
    }
    std::string py_worker = resolve_python_worker_script();
    bool needs_python = false;
    for (const auto& c : plan.configs) if (c.method == "D" || c.method == "E" || c.method == "F") needs_python = true;
    if (needs_python && py_worker.empty()) {
        std::cerr << "python_worker.py not found next to exe or via CSVBENCH_PYTHON_WORKER\n";
        return 3;
    }
    std::string exe_path = get_executable_path();
    if (exe_path.empty()) { std::cerr << "cannot locate executable path for workers\n"; return 6; }

    // Independent per-method full verification (outside timed runs), cached per batch.
    std::vector<MethodFullCheck> full_checks;
    fs::path full_cache = out_fs / "method_full_checks.json";
    if (!load_method_full_cache(full_cache.string(), plan, full_checks)) {
        compute_method_full_checks(plan, out_dir, exe_path, full_checks);
        save_method_full_cache(full_cache.string(), plan, full_checks);
    }
    if (!write_text(out_fs / "dataset_checks.csv", build_dataset_checks_csv(plan))) {
        std::cerr << "cannot write dataset_checks.csv\n"; return 3;
    }

    auto append_thread_evidence = [&](const RunRecord& rec, const Config& cfg, const WorkerOutcome& wo) {
        if (!plan.thread_evidence) return;
        Json e = Json::object();
        e.set("schema_version", Json::string(kSchemaVersion));
        e.set("batch_id", Json::string(plan.batch_id));
        e.set("run_id", Json::string(rec.run_id));
        e.set("phase", Json::string(rec.phase));
        e.set("repeat_index", Json::integer(rec.repeat_index));
        e.set("dataset_id", Json::string(rec.dataset_id));
        e.set("method", Json::string(cfg.method));
        e.set("config_id", Json::string(cfg.config_id));
        e.set("threads_requested", cfg.threads_requested ? Json::integer(*cfg.threads_requested) : Json::null());
        e.set("mode", Json::string(cfg.mode));
        e.set("chunk_rows", cfg.chunk_rows ? Json::integer(*cfg.chunk_rows) : Json::null());
        e.set("library_threading_enabled", wo.library_threading >= 0 ? Json::integer(wo.library_threading) : Json::null());
        e.set("library_parse_worker_count", wo.library_parse_worker_count >= 0 ? Json::integer(wo.library_parse_worker_count) : Json::null());
        e.set("library_speculative_chunks", wo.library_speculative_chunks >= 0 ? Json::integer(wo.library_speculative_chunks) : Json::null());
        e.set("library_chunk_size", wo.library_chunk_size >= 0 ? Json::integer(wo.library_chunk_size) : Json::null());
        const ThreadObservation& o = wo.observation;
        e.set("observed_sampling", Json::boolean(o.sampled));
        e.set("sample_interval_ms", Json::number(o.sample_interval_ms));
        e.set("samples", Json::integer(o.samples));
        e.set("observed_os_threads_max", Json::integer(o.max_os_threads));
        e.set("observed_extra_threads_max", Json::integer(o.max_extra_threads));
        e.set("observed_active_extra_threads", Json::integer(o.active_extra_threads));
        e.set("active_threshold_ms", Json::number(o.active_threshold_ms));
        e.set("main_cpu_ms", Json::number(o.main_cpu_ms));
        e.set("extra_cpu_total_ms", Json::number(o.extra_cpu_total_ms));
        Json arr = Json::array();
        for (double v : o.extra_thread_cpu_ms) arr.push(Json::number(v));
        e.set("extra_thread_cpu_ms", arr);
        e.set("threads_actual_recorded", rec.threads_actual ? Json::integer(*rec.threads_actual) : Json::null());
        std::ofstream app(out_fs / "thread_evidence.jsonl", std::ios::binary | std::ios::app);
        if (app) {
            std::string line = e.dump(false) + "\n";
            app.write(line.data(), static_cast<std::streamsize>(line.size()));
        }
    };

    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    std::vector<RunRecord> new_records;
    bool interrupted = false;
    for (const auto& item : plan.items) {
        if (g_interrupt_flag) { interrupted = true; break; }
        std::string key = item_key(item, plan);
        if (existing_keys.count(key)) continue;
        const BCase& bc = plan.cases[item.case_idx];
        const BDataset& ds = plan.datasets[bc.dataset_idx];
        const Config& cfg = plan.configs[bc.config_idx];

        RunRecord rec;
        rec.schema_version = kSchemaVersion;
        rec.batch_id = plan.batch_id;
        rec.run_id = item.run_id;
        rec.phase = item.phase;
        rec.repeat_index = item.repeat_index;
        rec.environment_id = resolved_env;
        rec.dataset_id = ds.dataset_id;
        rec.file_sha256 = ds.file_sha256;
        rec.file_size_bytes = ds.file_size_bytes;
        rec.data_type = ds.data_type;
        rec.method = cfg.method;
        rec.config_id = cfg.config_id;
        rec.mode = cfg.mode;
        rec.threads_requested = cfg.threads_requested;
        rec.chunk_rows = cfg.chunk_rows;
        rec.check_id = "chk_run_" + item.run_id;

        emit_event(plan.batch_id, item.phase, item.run_id, "started", cfg.method, std::nullopt, std::nullopt, std::nullopt, "", "");
        WorkerOutcome wo = execute_worker(plan, cfg, ds, out_dir, item.run_id, exe_path, py_worker);
        if (wo.ok) {
            rec.elapsed_ms = wo.elapsed_ms;
            rec.total_ms = wo.total_ms;
            rec.baseline_ws_bytes = wo.baseline_ws_bytes;
            rec.peak_ws_bytes = wo.peak_ws_bytes;
            rec.threads_actual = wo.threads_actual ? wo.threads_actual : default_threads_actual_for(cfg);
            rec.row_count = wo.answer.row_count;
            rec.column_count = wo.answer.column_count;
            rec.sum = wo.answer.sum;
            rec.min = wo.answer.min;
            rec.max = wo.answer.max;
            rec.mean = wo.answer.mean;
            std::string detail;
            if (csv_light_match(wo.answer, ds.expected.answer, &detail)) {
                rec.status = "ok";
                rec.valid = true;
                rec.error = ErrorInfo::none();
            } else {
                rec.status = "mismatch";
                rec.valid = false;
                rec.error = ErrorInfo::make("E_MISMATCH", detail.empty() ? "light check mismatch" : detail);
            }
        } else {
            rec.status = status_for_error_code(wo.error.present ? wo.error.code : "E_INTERNAL");
            rec.valid = false;
            rec.error = wo.error.present ? wo.error : ErrorInfo::make("E_INTERNAL", "worker failed");
            rec.threads_actual = default_threads_actual_for(cfg);
        }
        // append-only write
        {
            std::ofstream app(runs_fs, std::ios::binary | std::ios::app);
            if (!app) { std::cerr << "cannot append to runs.jsonl\n"; return 3; }
            std::string line = run_to_json(rec).dump(false) + "\n";
            app.write(line.data(), static_cast<std::streamsize>(line.size()));
            app.flush();
            if (!app) { std::cerr << "failed writing runs.jsonl\n"; return 3; }
        }
        append_thread_evidence(rec, cfg, wo);
        new_records.push_back(rec);
        if (rec.status != "ok" || !rec.valid) {
            emit_event(plan.batch_id, item.phase, item.run_id, "error", cfg.method, std::nullopt, rec.status, rec.valid,
                       rec.error.present ? rec.error.code : "", rec.error.present ? rec.error.message : "");
        }
        emit_event(plan.batch_id, item.phase, item.run_id, "finished", cfg.method, std::string("done"), rec.status, rec.valid,
                   rec.error.present ? rec.error.code : "", rec.error.present ? rec.error.message : "");
    }
    if (g_interrupt_flag) interrupted = true;

    // Reload all records from disk for derived artifacts (keeps raw ordering)
    std::vector<RunRecord> all_records;
    int rc = 0;
    std::string rerr;
    if (!read_runs_file(runs_fs.string(), all_records, rerr, rc)) { std::cerr << rerr << "\n"; return rc; }
    std::string checks_csv = build_checks_csv(plan, resolved_env, all_records, full_checks);
    if (!write_text(out_fs / "checks.csv", checks_csv)) { std::cerr << "cannot write checks.csv\n"; return 3; }
    if (!write_text(out_fs / "dataset_checks.csv", build_dataset_checks_csv(plan))) {
        std::cerr << "cannot write dataset_checks.csv\n"; return 3;
    }
    size_t ngroups = 0, ncomplete = 0;
    std::string summary_csv = build_summary_csv(all_records, plan.runs_per_config, &ngroups, &ncomplete);
    if (!write_text(out_fs / "summary.csv", summary_csv)) { std::cerr << "cannot write summary.csv\n"; return 3; }
    if (interrupted) {
        std::cerr << "batch interrupted; partial records retained (" << all_records.size()
                  << " records written). Re-run with --resume to complete missing planned items.\n";
        return 1;
    }
    bool all_ok = true;
    for (const auto& r : all_records) {
        if (r.batch_id == plan.batch_id) {
            bool planned = false;
            // every record in batch should be planned; non-ok makes exit 1
            if (r.status != "ok" || !r.valid) all_ok = false;
            (void)planned;
        }
    }
    std::cerr << "batch completed: records=" << all_records.size() << ", groups=" << ngroups
              << ", complete_groups=" << ncomplete << ", all_ok=" << (all_ok ? "true" : "false") << "\n";
    return all_ok ? 0 : 1;
}

int cmd_summarize(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k); return it == opts.end() ? std::string() : it->second;
    };
    std::string runs_path = get("runs"), out_path = get("out");
    if (runs_path.empty() || out_path.empty()) {
        std::cerr << "summarize requires --runs <runs.jsonl> --out <summary.csv>\n";
        return 2;
    }
    int required_valid = 5;
    if (opts.count("required-valid")) {
        if (!parse_strict_int(opts.at("required-valid"), required_valid) || required_valid < 1) {
            std::cerr << "invalid --required-valid\n"; return 2;
        }
    } else if (opts.count("plan")) {
        std::string ptext, jerr;
        if (!read_file_bytes(opts.at("plan"), ptext)) { std::cerr << "cannot read plan file\n"; return 3; }
        Json pj;
        if (!Json::parse(ptext, pj, jerr) || !pj.is_object()) { std::cerr << "invalid plan JSON\n"; return 4; }
        long long rv = 0;
        if (!parse_int_json_field(pj, "runs_per_config", rv) || rv < 1) { std::cerr << "plan missing runs_per_config\n"; return 4; }
        required_valid = static_cast<int>(rv);
    }
    std::vector<RunRecord> records;
    std::string err;
    int exit_code = 0;
    if (!read_runs_file(runs_path, records, err, exit_code)) { std::cerr << err << "\n"; return exit_code; }
    size_t ngroups = 0, ncomplete = 0;
    std::string csv = build_summary_csv(records, required_valid, &ngroups, &ncomplete);
    if (!write_text(path_from_utf8(out_path), csv)) { std::cerr << "cannot write summary\n"; return 3; }
    Json j = Json::object();
    j.set("records", Json::integer(static_cast<long long>(records.size())));
    j.set("groups", Json::integer(static_cast<long long>(ngroups)));
    j.set("complete_groups", Json::integer(static_cast<long long>(ncomplete)));
    std::cout << j.dump(false) << "\n";
    return 0;
}

} // namespace csvbench
