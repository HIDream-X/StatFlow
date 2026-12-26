#include "analysis.h"
#include "stats_math.h"
#include "support/sha256.h"
#include "support/util.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <map>
#include <set>

namespace statflow {
namespace {

using std::string;
using std::vector;

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

string rec_id_of(long long idx1) {
    char b[32];
    std::snprintf(b, sizeof(b), "rec_%06lld", idx1);
    return string(b);
}

Json num_or_null(double v) {
    if (std::isnan(v) || !std::isfinite(v)) return Json::null();
    return Json::number(v);
}

bool parse_int_loose(const std::string& s, long long& out) {
    if (s.empty()) return false;
    size_t i = 0;
    bool neg = false;
    if (s[0] == '-') { neg = true; i = 1; if (s.size() == 1) return false; }
    unsigned long long acc = 0;
    const unsigned long long limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL;
    for (; i < s.size(); ++i) {
        if (s[i] < '0' || s[i] > '9') return false;
        unsigned d = static_cast<unsigned>(s[i] - '0');
        if (acc > (limit - d) / 10ULL) return false;
        acc = acc * 10ULL + d;
    }
    if (neg) out = (acc == 9223372036854775808ULL) ? (-9223372036854775807LL - 1) : -static_cast<long long>(acc);
    else out = static_cast<long long>(acc);
    return true;
}

bool parse_decimal_loose(const std::string& s, double& out) {
    if (s.empty()) return false;
    size_t i = 0;
    if (s[i] == '-') { ++i; if (i >= s.size()) return false; }
    size_t digits = 0;
    while (i < s.size() && s[i] >= '0' && s[i] <= '9') { ++i; ++digits; }
    if (digits == 0) return false;
    if (i < s.size()) {
        if (s[i] != '.') return false;
        ++i;
        size_t frac = 0;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') { ++i; ++frac; }
        if (frac == 0) return false;
    }
    if (i != s.size()) return false;
    return parse_strict_double_text(s, out);
}

bool is_numeric_type(const string& t) { return t == "numeric_integer" || t == "numeric_decimal"; }

bool raw_missing(const Dictionary& D, const DictColumn& c, const std::string& raw) {
    for (const auto& t : c.missing_tokens) if (raw == t) return true;
    for (const auto& t : D.global_missing_tokens) if (raw == t) return true;
    if (D.blank_is_missing && raw.empty()) return true;
    if (c.type == "multi_select" && c.blank_is_missing && raw.empty()) return true;
    return false;
}

bool cmp_num(double a, const string& op, double b) {
    if (op == "lt") return a < b;
    if (op == "le") return a <= b;
    if (op == "gt") return a > b;
    if (op == "ge") return a >= b;
    if (op == "eq") return a == b;
    if (op == "ne") return a != b;
    return false;
}

bool in_scale(const DictColumn& c, int v) {
    for (int s : c.scale) if (s == v) return true;
    return false;
}

bool in_options(const DictColumn& c, const std::string& v) {
    for (const auto& o : c.options) if (o == v) return true;
    return false;
}

vector<string> split_multi(const std::string& raw, const std::string& sep) {
    vector<string> out;
    if (sep.empty()) { out.push_back(raw); return out; }
    size_t start = 0;
    while (true) {
        size_t p = raw.find(sep, start);
        if (p == std::string::npos) {
            out.push_back(raw.substr(start));
            break;
        }
        out.push_back(raw.substr(start, p - start));
        start = p + sep.size();
    }
    return out;
}

struct WarnBag {
    vector<Json> items;
    void add(const std::string& code, const std::string& message, const Json& details) {
        Json w = Json::object();
        w.set("code", Json::string(code));
        w.set("message", Json::string(message));
        w.set("details", details);
        items.push_back(std::move(w));
    }
};

enum class VState { Answered, Missing, Skipped };

struct ColScan {
    vector<VState> state;
    vector<char> has_int;
    vector<long long> iv;
    vector<char> has_double;
    vector<double> dv;
};

Json json_str_array(const vector<string>& v) {
    Json a = Json::array();
    for (const auto& s : v) a.push(Json::string(s));
    return a;
}

// Alpha for a set of item score columns over the fixed complete-case sample.
struct AlphaResult {
    bool computable = false;
    std::string reason_code;
    vector<Frac> item_vars;
    Frac total_var;
    Frac alpha;
    bool have_alpha = false;
    bool have_variances = false;
};

AlphaResult compute_alpha(const vector<vector<long long>>& items, bool want_deleted,
                          vector<std::pair<string, Json>>& deleted_out) {
    AlphaResult r;
    const size_t k = items.size();
    const size_t n = items.empty() ? 0 : items[0].size();
    if (k < 2) { r.reason_code = "TOO_FEW_ITEMS"; }
    else if (n < 2) { r.reason_code = "INSUFFICIENT_SAMPLES"; }
    if (n >= 2) {
        r.have_variances = true;
        Frac sum_vars = frac_make(0, 1);
        for (size_t i = 0; i < k; ++i) {
            Frac fv;
            frac_sample_variance(items[i], fv);
            r.item_vars.push_back(fv);
            sum_vars = frac_add(sum_vars, fv);
        }
        vector<long long> totals(n, 0);
        for (size_t i = 0; i < k; ++i) for (size_t j = 0; j < n; ++j) totals[j] += items[i][j];
        frac_sample_variance(totals, r.total_var);
        if (k >= 2) {
            if (r.total_var.num == 0) r.reason_code = "TOTAL_VARIANCE_ZERO";
            else {
                // alpha = k/(k-1) * (1 - sum_vars/total_var)
                Frac one = frac_make(1, 1);
                Frac ratio = frac_div(sum_vars, r.total_var);
                Frac one_minus = frac_sub(one, ratio);
                Frac kk = frac_make(static_cast<__int128>(k), 1);
                Frac km1 = frac_make(static_cast<__int128>(k - 1), 1);
                r.alpha = frac_mul(frac_div(kk, km1), one_minus);
                r.computable = true;
                r.have_alpha = true;
            }
        }
    }
    if (r.computable && want_deleted && k >= 2) {
        for (size_t drop = 0; drop < k; ++drop) {
            vector<vector<long long>> sub;
            for (size_t i = 0; i < k; ++i) if (i != drop) sub.push_back(items[i]);
            vector<std::pair<string, Json>> tmp;
            AlphaResult subr = compute_alpha(sub, false, tmp);
            deleted_out.push_back({std::to_string(drop), subr.computable ? Json::number(frac_double(subr.alpha)) : Json::null()});
        }
    }
    return r;
}

} // namespace

bool run_analysis(const AnalysisInput& in, Json& results, Json& warnings_out, ReadIssue& issue) {
    const Dictionary& D = in.dict;
    const size_t ncol = D.columns.size();
    const size_t nrec = in.rows.size();
    WarnBag warns;

    vector<string> qids(nrec), rids(nrec);
    for (size_t i = 0; i < nrec; ++i) {
        rids[i] = rec_id_of(static_cast<long long>(i) + 1);
        qids[i] = (D.record_id_index < in.rows[i].size()) ? in.rows[i][D.record_id_index] : std::string();
    }
    {
        std::map<std::string, std::vector<std::string>> byq;
        for (size_t i = 0; i < nrec; ++i) byq[qids[i]].push_back(rids[i]);
        for (const auto& kv : byq) {
            if (kv.second.size() > 1) {
                Json d = Json::object();
                d.set("record_id", Json::string(kv.first));
                d.set("records", json_str_array(kv.second));
                warns.add("W_DUPLICATE_RECORD_ID", "问卷编号重复（按编号去重/排除时视为同一人）", d);
            }
        }
    }

    // ---------- review actions (exclude / undo, last action wins) ----------
    std::set<std::string> known(qids.begin(), qids.end());
    std::set<std::string> excluded;
    Json applied_actions = Json::array();
    for (size_t k = 0; k < in.review_actions.size(); ++k) {
        const ReviewAction& a = in.review_actions[k];
        if (a.action != "exclude" && a.action != "undo") {
            issue.code = "E_ARG";
            issue.message = "复核日志动作必须是 exclude 或 undo";
            issue.details = Json::object();
            issue.details.set("index", Json::integer(static_cast<long long>(k)));
            issue.details.set("action", Json::string(a.action));
            issue.finalize();
            return false;
        }
        if (!known.count(a.record_id)) {
            issue.code = "E_ARG";
            issue.message = "复核日志引用了不存在的问卷编号: " + a.record_id;
            issue.details = Json::object();
            issue.details.set("index", Json::integer(static_cast<long long>(k)));
            issue.details.set("record_id", Json::string(a.record_id));
            issue.finalize();
            return false;
        }
        if (a.action == "exclude") excluded.insert(a.record_id);
        else excluded.erase(a.record_id);
        Json aj = Json::object();
        aj.set("sequence", Json::integer(static_cast<long long>(k) + 1));
        aj.set("action", Json::string(a.action));
        aj.set("record_id", Json::string(a.record_id));
        applied_actions.push(aj);
    }
    vector<char> active(nrec, 0);
    long long active_count = 0;
    for (size_t i = 0; i < nrec; ++i) {
        active[i] = excluded.count(qids[i]) ? 0 : 1;
        active_count += active[i];
    }
    vector<string> active_ids, excluded_ids;
    {
        std::set<std::string> seen_active, seen_excl;
        for (size_t i = 0; i < nrec; ++i) {
            if (active[i]) { if (seen_active.insert(qids[i]).second) active_ids.push_back(qids[i]); }
            else { if (seen_excl.insert(qids[i]).second) excluded_ids.push_back(qids[i]); }
        }
        std::sort(excluded_ids.begin(), excluded_ids.end());
    }

    // ---------- screening rules (evaluated on ALL records; original answers never rewritten) ----------
    Json rule_list = Json::array();
    Json rule_hits = Json::object();
    std::set<std::string> hit_distinct;
    for (const auto& r : D.screening_rules) {
        Json rj = Json::object();
        rj.set("rule_id", Json::string(r.rule_id));
        rj.set("name", Json::string(r.name));
        rj.set("type", Json::string(r.type));
        rj.set("column_id", Json::string(r.column_id));
        rj.set("op", Json::string(r.op));
        rj.set("value", r.value_is_int ? Json::integer(r.value_int) : Json::number(r.value));
        rj.set("when_missing", Json::string(r.when_missing));
        rj.set("message", Json::string(r.message));
        rule_list.push(rj);
        int ci = D.column_index(r.column_id);
        const DictColumn& col = D.columns[static_cast<size_t>(ci)];
        Json hits = Json::array();
        std::set<std::string> seen;
        for (size_t i = 0; i < nrec; ++i) {
            const std::string& raw = in.rows[i][static_cast<size_t>(ci)];
            if (raw_missing(D, col, raw)) continue;
            bool trig = false;
            if (col.type == "numeric_integer") {
                long long v = 0;
                if (parse_int_loose(raw, v)) trig = cmp_num(static_cast<double>(v), r.op, r.value);
            } else {
                double v = 0.0;
                if (parse_decimal_loose(raw, v)) trig = cmp_num(v, r.op, r.value);
            }
            if (trig && seen.insert(qids[i]).second) {
                hits.push(Json::string(qids[i]));
                hit_distinct.insert(qids[i]);
            }
        }
        rule_hits.set(r.rule_id, hits);
    }
    vector<string> hit_vec(hit_distinct.begin(), hit_distinct.end());
    vector<string> pending_ids;
    for (const auto& id : hit_distinct) if (!excluded.count(id)) pending_ids.push_back(id);

    // ---------- skip rules ----------
    vector<vector<char>> skip_hit(nrec, vector<char>(ncol, 0));
    Json skip_rules_json = Json::array();
    for (const auto& r : D.skip_rules) {
        int wi = D.column_index(r.when_column_id);
        const DictColumn& wcol = D.columns[static_cast<size_t>(wi)];
        long long met = 0;
        Json skipped_counts = Json::object();
        for (const auto& aff : r.affects) skipped_counts.set(aff, Json::integer(0));
        Json violations = Json::array();
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            const std::string& raw = in.rows[i][static_cast<size_t>(wi)];
            if (raw_missing(D, wcol, raw)) continue;
            bool met_cond = false;
            bool num_col = is_numeric_type(wcol.type) || wcol.type == "ordinal";
            if (num_col) {
                double rv = 0.0;
                if (!parse_decimal_loose(raw, rv)) continue;
                if (r.when_value_is_numeric) met_cond = cmp_num(rv, r.when_op, r.when_value_num);
                else if (r.when_op == "eq") met_cond = (raw == r.when_value);
                else if (r.when_op == "ne") met_cond = (raw != r.when_value);
            } else {
                if (r.when_op == "eq") met_cond = (raw == r.when_value);
                else if (r.when_op == "ne") met_cond = (raw != r.when_value);
            }
            if (!met_cond) continue;
            ++met;
            for (const auto& aff : r.affects) {
                int aj = D.column_index(aff);
                if (raw_missing(D, D.columns[static_cast<size_t>(aj)], in.rows[i][static_cast<size_t>(aj)])) {
                    skip_hit[i][static_cast<size_t>(aj)] = 1;
                    skipped_counts.set(aff, Json::integer(skipped_counts.get_int(aff, 0) + 1));
                } else {
                    Json vj = Json::object();
                    vj.set("record_id", Json::string(rids[i]));
                    vj.set("questionnaire_id", Json::string(qids[i]));
                    vj.set("column_id", Json::string(aff));
                    violations.push(vj);
                }
            }
        }
        if (violations.arr.empty()) {
            // no warning
        } else {
            Json d = Json::object();
            d.set("rule_id", Json::string(r.rule_id));
            d.set("violation_count", Json::integer(static_cast<long long>(violations.arr.size())));
            Json sample = Json::array();
            for (size_t k = 0; k < violations.arr.size() && k < 20; ++k) sample.push(violations.arr[k]);
            d.set("records", sample);
            warns.add("W_SKIP_VIOLATION", "跳答规则命中但受影响字段非空（保留原值，不静默删除）", d);
        }
        Json sj = Json::object();
        sj.set("rule_id", Json::string(r.rule_id));
        sj.set("name", Json::string(r.name));
        sj.set("met_rows", Json::integer(met));
        sj.set("skipped_counts", skipped_counts);
        sj.set("violations", violations);
        skip_rules_json.push(sj);
    }

    // ---------- per-column value states & parsed values (active records only) ----------
    vector<ColScan> scan(ncol);
    for (size_t j = 0; j < ncol; ++j) {
        scan[j].state.assign(nrec, VState::Missing);
        scan[j].has_int.assign(nrec, 0);
        scan[j].iv.assign(nrec, 0);
        scan[j].has_double.assign(nrec, 0);
        scan[j].dv.assign(nrec, 0.0);
    }
    vector<vector<string>> unknown_vals(ncol), unknown_rids(ncol);
    for (size_t i = 0; i < nrec; ++i) {
        if (!active[i]) continue;
        for (size_t j = 0; j < ncol; ++j) {
            const DictColumn& c = D.columns[j];
            const std::string& raw = in.rows[i][j];
            if (raw_missing(D, c, raw)) {
                scan[j].state[i] = skip_hit[i][j] ? VState::Skipped : VState::Missing;
                continue;
            }
            bool ok = true;
            if (c.type == "numeric_integer") {
                long long v = 0;
                if (parse_int_loose(raw, v)) {
                    scan[j].has_int[i] = 1;
                    scan[j].iv[i] = v;
                    scan[j].has_double[i] = 1;
                    scan[j].dv[i] = static_cast<double>(v);
                } else ok = false;
            } else if (c.type == "numeric_decimal") {
                double v = 0.0;
                if (parse_decimal_loose(raw, v)) {
                    scan[j].has_double[i] = 1;
                    scan[j].dv[i] = v;
                } else ok = false;
            } else if (c.type == "ordinal") {
                long long v = 0;
                if (parse_int_loose(raw, v) && v >= -2147483648LL && v <= 2147483647LL &&
                    in_scale(c, static_cast<int>(v))) {
                    scan[j].has_int[i] = 1;
                    scan[j].iv[i] = v;
                    scan[j].has_double[i] = 1;
                    scan[j].dv[i] = static_cast<double>(v);
                } else ok = false;
            } else if (c.type == "single_choice") {
                if (!in_options(c, raw)) ok = false;
            } else {
                // multi_select / text / id_text: non-missing text is answered; multi tokens checked later
            }
            if (ok) scan[j].state[i] = VState::Answered;
            else {
                scan[j].state[i] = VState::Missing;
                unknown_vals[j].push_back(raw);
                unknown_rids[j].push_back(rids[i]);
            }
        }
    }
    for (size_t j = 0; j < ncol; ++j) {
        if (unknown_vals[j].empty()) continue;
        Json d = Json::object();
        d.set("column_id", Json::string(D.columns[j].column_id));
        std::set<std::string> uniq(unknown_vals[j].begin(), unknown_vals[j].end());
        Json vals = Json::array();
        for (const auto& v : uniq) vals.push(Json::string(v));
        d.set("values", vals);
        d.set("count", Json::integer(static_cast<long long>(unknown_vals[j].size())));
        Json rd = Json::array();
        for (size_t k = 0; k < unknown_rids[j].size() && k < 50; ++k) rd.push(Json::string(unknown_rids[j][k]));
        d.set("records", rd);
        warns.add("W_UNKNOWN_VALUE", "字段取值不在字典声明的选项/刻度内，按缺失处理（原值不改写）", d);
    }

    // ---------- value_state_counts ----------
    Json value_state_counts = Json::object();
    for (size_t j = 0; j < ncol; ++j) {
        const DictColumn& c = D.columns[j];
        long long ans = 0, miss = 0, skip = 0, zero = 0;
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            if (scan[j].state[i] == VState::Answered) {
                ++ans;
                if (scan[j].has_double[i] && scan[j].dv[i] == 0.0) ++zero;
            } else if (scan[j].state[i] == VState::Skipped) ++skip;
            else ++miss;
        }
        Json cj = Json::object();
        cj.set("answered", Json::integer(ans));
        cj.set("missing", Json::integer(miss));
        cj.set("skipped", Json::integer(skip));
        if (is_numeric_type(c.type)) cj.set("zero_within_answered", Json::integer(zero));
        value_state_counts.set(c.column_id, cj);
    }

    // ---------- frequencies (single_choice, ordinal) ----------
    Json frequencies = Json::object();
    for (size_t j = 0; j < ncol; ++j) {
        const DictColumn& c = D.columns[j];
        if (c.type != "single_choice" && c.type != "ordinal") continue;
        vector<string> cats;
        if (c.type == "single_choice") cats = c.options;
        else for (int s : c.scale) cats.push_back(std::to_string(s));
        long long answered = 0, miss = 0, skip = 0;
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            if (scan[j].state[i] == VState::Answered) ++answered;
            else if (scan[j].state[i] == VState::Skipped) ++skip;
            else ++miss;
        }
        Json cats_j = Json::array();
        for (const auto& cat : cats) {
            long long cnt = 0;
            vector<string> ids;
            for (size_t i = 0; i < nrec; ++i) {
                if (!active[i] || scan[j].state[i] != VState::Answered) continue;
                const std::string& raw = in.rows[i][j];
                if (raw == cat) { ++cnt; ids.push_back(qids[i]); }
            }
            Json cj = Json::object();
            cj.set("value", Json::string(cat));
            auto it = c.option_labels.find(cat);
            cj.set("label", Json::string(it != c.option_labels.end() ? it->second : cat));
            cj.set("count", Json::integer(cnt));
            cj.set("valid_percent", answered > 0 ? Json::number(100.0 * static_cast<double>(cnt) / static_cast<double>(answered)) : Json::null());
            cj.set("ids", json_str_array(ids));
            cats_j.push(cj);
        }
        Json fj = Json::object();
        fj.set("column_id", Json::string(c.column_id));
        fj.set("name", Json::string(c.name));
        fj.set("label", Json::string(c.label));
        fj.set("type", Json::string(c.type));
        fj.set("valid_answered", Json::integer(answered));
        fj.set("missing", Json::integer(miss));
        fj.set("skipped", Json::integer(skip));
        fj.set("denominator", Json::string("valid_answered"));
        fj.set("categories", cats_j);
        frequencies.set(c.column_id, fj);
    }

    // ---------- descriptive statistics (numeric_integer / numeric_decimal; Welford + type 7) ----------
    Json descriptive = Json::array();
    for (size_t j = 0; j < ncol; ++j) {
        const DictColumn& c = D.columns[j];
        if (!is_numeric_type(c.type)) continue;
        vector<double> vals;
        long long sum_int = 0;
        double sum_dec = 0.0;
        long long miss = 0, skip = 0;
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            if (scan[j].state[i] == VState::Answered) {
                vals.push_back(scan[j].dv[i]);
                if (c.type == "numeric_integer") sum_int += scan[j].iv[i];
                else sum_dec += scan[j].dv[i];
            } else if (scan[j].state[i] == VState::Skipped) ++skip;
            else ++miss;
        }
        Welford w;
        for (double v : vals) w.add(v);
        const long long n = static_cast<long long>(vals.size());
        Json dj = Json::object();
        dj.set("column_id", Json::string(c.column_id));
        dj.set("name", Json::string(c.name));
        dj.set("label", Json::string(c.label));
        dj.set("type", Json::string(c.type));
        dj.set("n", Json::integer(n));
        dj.set("missing", Json::integer(miss));
        dj.set("skipped", Json::integer(skip));
        dj.set("sum", c.type == "numeric_integer" ? Json::integer(sum_int) : Json::number(sum_dec));
        dj.set("mean", n >= 1 ? Json::number(w.mean()) : Json::null());
        double var = n >= 2 ? w.sample_variance() : kNaN;
        dj.set("sample_variance", num_or_null(var));
        dj.set("sample_sd", num_or_null(n >= 2 ? std::sqrt(w.sample_variance()) : kNaN));
        if (c.type == "numeric_integer") {
            if (n >= 1) {
                long long mn = scan[j].iv[0], mx = scan[j].iv[0];
                bool first = true;
                for (size_t i = 0; i < nrec; ++i) {
                    if (!active[i] || scan[j].state[i] != VState::Answered) continue;
                    long long v = scan[j].iv[i];
                    if (first) { mn = mx = v; first = false; }
                    else { if (v < mn) mn = v; if (v > mx) mx = v; }
                }
                dj.set("min", Json::integer(mn));
                dj.set("max", Json::integer(mx));
            } else {
                dj.set("min", Json::null());
                dj.set("max", Json::null());
            }
        } else {
            if (n >= 1) {
                auto mm = std::minmax_element(vals.begin(), vals.end());
                dj.set("min", Json::number(*mm.first));
                dj.set("max", Json::number(*mm.second));
            } else {
                dj.set("min", Json::null());
                dj.set("max", Json::null());
            }
        }
        dj.set("median", n >= 1 ? num_or_null(quantile_type7(vals, 0.5)) : Json::null());
        dj.set("q1", n >= 1 ? num_or_null(quantile_type7(vals, 0.25)) : Json::null());
        dj.set("q3", n >= 1 ? num_or_null(quantile_type7(vals, 0.75)) : Json::null());
        dj.set("quantile_method", Json::string("type7_linear"));
        dj.set("variance", Json::string("sample_n_minus_1"));
        Json comp = Json::object();
        comp.set("mean", Json::boolean(n >= 1));
        comp.set("sample_variance", Json::boolean(n >= 2));
        comp.set("quantiles", Json::boolean(n >= 1));
        dj.set("computable", comp);
        dj.set("notes", Json::string("n<2 时样本方差/标准差不可算返回 null；type 7 精确分位数需保留整列排序副本（O(n) 额外内存），未使用流式近似"));
        descriptive.push(dj);
    }

    // ---------- coding: reverse scoring ----------
    Json reverse_scores = Json::object();
    for (size_t j = 0; j < ncol; ++j) {
        const DictColumn& c = D.columns[j];
        if (!c.reverse_scored) continue;
        Json rj = Json::object();
        rj.set("formula", Json::string(c.reverse_formula));
        Json ids = Json::array();
        ids.push(Json::string(c.column_id));
        rj.set("reverse_item_ids", ids);
        Json values = Json::object();
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i] || scan[j].state[i] != VState::Answered || !scan[j].has_int[i]) continue;
            long long rawv = scan[j].iv[i];
            Json vj = Json::object();
            vj.set("raw", Json::integer(rawv));
            vj.set("reverse", Json::integer(static_cast<long long>(c.reverse_constant) - rawv));
            values.set(qids[i], vj);
        }
        rj.set("values", values);
        rj.set("note", Json::string("缺失值不参与反向计算；原始值与编码后值均保留"));
        reverse_scores.set(c.column_id, rj);
    }

    // ---------- coding: multi-select ----------
    Json multi_json = Json::object();
    for (size_t j = 0; j < ncol; ++j) {
        const DictColumn& c = D.columns[j];
        if (c.type != "multi_select") continue;
        vector<string> answered_ids, missing_ids, skipped_ids;
        std::map<std::string, vector<string>> opt_ids;
        for (const auto& o : c.options) opt_ids[o] = {};
        long long total_sel = 0;
        long long unknown_tokens = 0;
        vector<string> unknown_token_list;
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            VState st = scan[j].state[i];
            if (st == VState::Skipped) { skipped_ids.push_back(qids[i]); continue; }
            if (st == VState::Missing) { missing_ids.push_back(qids[i]); continue; }
            answered_ids.push_back(qids[i]);
            vector<string> toks = split_multi(in.rows[i][j], c.separator);
            std::set<std::string> chosen;
            for (const auto& t : toks) {
                if (t.empty()) continue;
                if (opt_ids.count(t)) chosen.insert(t);
                else { ++unknown_tokens; unknown_token_list.push_back(t); }
            }
            for (const auto& t : chosen) {
                opt_ids[t].push_back(qids[i]);
                ++total_sel;
            }
        }
        if (unknown_tokens > 0) {
            Json d = Json::object();
            d.set("column_id", Json::string(c.column_id));
            d.set("count", Json::integer(unknown_tokens));
            std::set<std::string> uq(unknown_token_list.begin(), unknown_token_list.end());
            Json vals = Json::array();
            for (const auto& v : uq) vals.push(Json::string(v));
            d.set("values", vals);
            warns.add("W_UNKNOWN_OPTION", "多选题中出现字典未声明的选项（未计入选项统计）", d);
        }
        long long valid_answered = static_cast<long long>(answered_ids.size());
        Json options_j = Json::object();
        for (const auto& o : c.options) {
            const auto& ids = opt_ids[o];
            long long sel = static_cast<long long>(ids.size());
            Json oj = Json::object();
            oj.set("selected_by", Json::integer(sel));
            oj.set("ids", json_str_array(ids));
            oj.set("case_percent", valid_answered > 0 ? Json::number(100.0 * static_cast<double>(sel) / static_cast<double>(valid_answered)) : Json::null());
            oj.set("response_percent", total_sel > 0 ? Json::number(100.0 * static_cast<double>(sel) / static_cast<double>(total_sel)) : Json::null());
            options_j.set(o, oj);
        }
        Json mj = Json::object();
        mj.set("column_id", Json::string(c.column_id));
        mj.set("name", Json::string(c.name));
        mj.set("label", Json::string(c.label));
        mj.set("separator", Json::string(c.separator));
        mj.set("valid_respondents_answered", Json::integer(valid_answered));
        mj.set("missing_respondents", Json::integer(static_cast<long long>(missing_ids.size())));
        mj.set("skipped_respondents", Json::integer(static_cast<long long>(skipped_ids.size())));
        mj.set("answered_ids", json_str_array(answered_ids));
        mj.set("missing_ids", json_str_array(missing_ids));
        mj.set("skipped_ids", json_str_array(skipped_ids));
        mj.set("total_selections", Json::integer(total_sel));
        mj.set("unknown_tokens_selected", Json::integer(unknown_tokens));
        mj.set("options", options_j);
        Json den = Json::object();
        den.set("case_percent", Json::string("选中人数 / 有效填答人数=" + std::to_string(valid_answered)));
        den.set("response_percent", Json::string("选中次数 / 总选择次数=" + std::to_string(total_sel)));
        mj.set("denominator_rules", den);
        mj.set("note", Json::string("空白按漏答处理，不计入分母；个案百分比之和可超过 100%；未选选项为 not_selected"));
        multi_json.set(c.column_id, mj);
        Json* vsc_entry = value_state_counts.find_mut(c.column_id);
        if (vsc_entry) vsc_entry->set("selected_total", Json::integer(total_sel));
    }

    // ---------- reliability alpha ----------
    Json alpha_json = Json::null();
    if (D.reliability.present) {
        const ReliabilitySpec& rs = D.reliability;
        const size_t k = rs.item_column_ids.size();
        vector<size_t> item_idx;
        for (const auto& id : rs.item_column_ids) item_idx.push_back(static_cast<size_t>(D.column_index(id)));
        vector<vector<long long>> item_scores(k);
        vector<long long> total_scores;
        vector<string> used_rids;
        long long n_in_file = active_count;
        for (size_t i = 0; i < nrec; ++i) {
            if (!active[i]) continue;
            bool complete = true;
            vector<long long> scores(k);
            for (size_t t = 0; t < k; ++t) {
                const DictColumn& c = D.columns[item_idx[t]];
                size_t j = item_idx[t];
                if (scan[j].state[i] != VState::Answered || !scan[j].has_int[i]) { complete = false; break; }
                long long v = scan[j].iv[i];
                if (c.reverse_scored) v = static_cast<long long>(c.reverse_constant) - v;
                scores[t] = v;
            }
            if (!complete) continue;
            long long tot = 0;
            for (size_t t = 0; t < k; ++t) { item_scores[t].push_back(scores[t]); tot += scores[t]; }
            total_scores.push_back(tot);
            used_rids.push_back(rids[i]);
        }
        long long n_used = static_cast<long long>(used_rids.size());
        vector<std::pair<string, Json>> deleted_vals;
        AlphaResult ar = compute_alpha(item_scores, true, deleted_vals);

        Json aj = Json::object();
        aj.set("scale_id", Json::string(rs.scale_id));
        aj.set("label", Json::string(rs.label));
        aj.set("formula", Json::string("alpha = k/(k-1) * (1 - sum(item_variance_i)/total_variance); sample variance n-1"));
        aj.set("item_column_ids", json_str_array(rs.item_column_ids));
        Json rev_ids = Json::array();
        for (const auto& id : rs.reverse_item_column_ids) rev_ids.push(Json::string(id));
        for (const auto& id : rs.item_column_ids) {
            const DictColumn* c = D.find_column(id);
            if (c && c->reverse_scored) {
                bool present = false;
                for (const auto& r : rs.reverse_item_column_ids) if (r == id) present = true;
                if (!present) rev_ids.push(Json::string(id));
            }
        }
        aj.set("reverse_item_column_ids", rev_ids);
        aj.set("sample_rule", Json::string("complete_case_fixed"));
        aj.set("complete_case_required", Json::boolean(true));
        aj.set("status", Json::string(ar.computable ? "computable" : "not_computable"));
        aj.set("reason_code", ar.computable ? Json::null() : Json::string(ar.reason_code));
        aj.set("k", Json::integer(static_cast<long long>(k)));
        aj.set("n_in_file", Json::integer(n_in_file));
        aj.set("n_used", Json::integer(n_used));
        aj.set("n_excluded_missing", Json::integer(n_in_file - n_used));
        aj.set("used_record_ids", json_str_array(used_rids));
        Json scores_by_item = Json::object();
        for (size_t t = 0; t < k; ++t) {
            Json arr = Json::array();
            for (long long v : item_scores[t]) arr.push(Json::integer(v));
            scores_by_item.set(rs.item_column_ids[t], arr);
        }
        aj.set("item_scores_after_reverse", scores_by_item);
        if (ar.have_variances) {
            Json iv = Json::array();
            for (const auto& f : ar.item_vars) iv.push(Json::number(frac_double(f)));
            aj.set("item_variances", iv);
            Json ts = Json::array();
            for (long long v : total_scores) ts.push(Json::integer(v));
            aj.set("total_scores", ts);
            aj.set("total_variance", Json::number(frac_double(ar.total_var)));
        } else {
            aj.set("item_variances", Json::null());
            aj.set("total_scores", Json::null());
            aj.set("total_variance", Json::null());
        }
        aj.set("alpha", ar.have_alpha ? Json::number(frac_double(ar.alpha)) : Json::null());
        aj.set("alpha_exact", ar.have_alpha ? Json::string(frac_string(ar.alpha)) : Json::null());
        if (ar.computable) {
            Json del = Json::object();
            for (size_t t = 0; t < k && t < deleted_vals.size(); ++t) {
                del.set("drop_" + rs.item_column_ids[t], deleted_vals[t].second);
            }
            aj.set("deleted_item_alpha", del);
        } else {
            aj.set("deleted_item_alpha", Json::null());
        }
        aj.set("note", Json::string("α 不证明效度；默认题组完整样本固定，删题前后使用同一批样本；不可计算时给出原因码"));
        alpha_json = aj;
    }

    // ---------- crosstabs + chi-square for every ordered pair of single_choice columns ----------
    vector<size_t> sc_cols;
    for (size_t j = 0; j < ncol; ++j) if (D.columns[j].type == "single_choice") sc_cols.push_back(j);
    Json crosstabs = Json::array();
    Json chi_list = Json::array();
    const double alpha_sig = D.defaults.significance_alpha;
    for (size_t a = 0; a < sc_cols.size(); ++a) {
        for (size_t b = a + 1; b < sc_cols.size(); ++b) {
            const size_t jr = sc_cols[a], jc = sc_cols[b];
            const DictColumn& cr = D.columns[jr];
            const DictColumn& cc = D.columns[jc];
            const size_t R = cr.options.size(), C = cc.options.size();
            std::map<std::string, size_t> rmap, cmap;
            for (size_t r = 0; r < R; ++r) rmap[cr.options[r]] = r;
            for (size_t c = 0; c < C; ++c) cmap[cc.options[c]] = c;
            vector<vector<long long>> obs(R, vector<long long>(C, 0));
            long long missing_row = 0, missing_col = 0, pair_missing = 0;
            for (size_t i = 0; i < nrec; ++i) {
                if (!active[i]) continue;
                bool r_ok = scan[jr].state[i] == VState::Answered;
                bool c_ok = scan[jc].state[i] == VState::Answered;
                if (!r_ok) ++missing_row;
                if (!c_ok) ++missing_col;
                if (!r_ok || !c_ok) { ++pair_missing; continue; }
                auto itr = rmap.find(in.rows[i][jr]);
                auto itc = cmap.find(in.rows[i][jc]);
                if (itr == rmap.end() || itc == cmap.end()) { ++pair_missing; continue; }
                obs[itr->second][itc->second]++;
            }
            vector<long long> row_tot(R, 0), col_tot(C, 0);
            long long n = 0;
            for (size_t r = 0; r < R; ++r) for (size_t c = 0; c < C; ++c) {
                row_tot[r] += obs[r][c];
                col_tot[c] += obs[r][c];
                n += obs[r][c];
            }
            const std::string table_id = cr.column_id + "_x_" + cc.column_id;
            auto mat_int = [&](const vector<vector<long long>>& m) {
                Json jm = Json::array();
                for (size_t r = 0; r < m.size(); ++r) {
                    Json row = Json::array();
                    for (long long v : m[r]) row.push(Json::integer(v));
                    jm.push(row);
                }
                return jm;
            };
            Json ct = Json::object();
            ct.set("table_id", Json::string(table_id));
            ct.set("row_column_id", Json::string(cr.column_id));
            ct.set("col_column_id", Json::string(cc.column_id));
            ct.set("row_label", Json::string(cr.label));
            ct.set("col_label", Json::string(cc.label));
            ct.set("rows", json_str_array(cr.options));
            ct.set("cols", json_str_array(cc.options));
            ct.set("observed", mat_int(obs));
            Json rtj = Json::array(), ctj = Json::array();
            for (long long v : row_tot) rtj.push(Json::integer(v));
            for (long long v : col_tot) ctj.push(Json::integer(v));
            ct.set("row_totals", rtj);
            ct.set("col_totals", ctj);
            ct.set("n", Json::integer(n));
            Json rp = Json::array(), cp = Json::array();
            for (size_t r = 0; r < R; ++r) {
                Json row = Json::array();
                for (size_t c = 0; c < C; ++c) {
                    row.push(row_tot[r] > 0 ? Json::number(100.0 * static_cast<double>(obs[r][c]) / static_cast<double>(row_tot[r])) : Json::null());
                }
                rp.push(row);
            }
            for (size_t r = 0; r < R; ++r) {
                Json row = Json::array();
                for (size_t c = 0; c < C; ++c) {
                    row.push(col_tot[c] > 0 ? Json::number(100.0 * static_cast<double>(obs[r][c]) / static_cast<double>(col_tot[c])) : Json::null());
                }
                cp.push(row);
            }
            ct.set("row_percent", rp);
            ct.set("col_percent", cp);
            Json miss = Json::object();
            miss.set("row_missing", Json::integer(missing_row));
            miss.set("col_missing", Json::integer(missing_col));
            miss.set("pair_missing", Json::integer(pair_missing));
            miss.set("excluded_records", Json::integer(static_cast<long long>(nrec) - active_count));
            ct.set("missing", miss);
            crosstabs.push(ct);

            // chi-square entry
            Json cj = Json::object();
            cj.set("table_id", Json::string(table_id));
            cj.set("row_column_id", Json::string(cr.column_id));
            cj.set("col_column_id", Json::string(cc.column_id));
            cj.set("rows", json_str_array(cr.options));
            cj.set("cols", json_str_array(cc.options));
            cj.set("observed", mat_int(obs));
            cj.set("row_totals", rtj);
            cj.set("col_totals", ctj);
            cj.set("n", Json::integer(n));
            cj.set("row_percent", rp);
            cj.set("col_percent", cp);
            cj.set("alpha", Json::number(alpha_sig));
            cj.set("method", Json::string("pearson_chi_square_no_continuity_correction"));
            cj.set("continuity_correction", Json::boolean(false));
            cj.set("p_value_library", Json::string("in-house regularized incomplete gamma Q(a,x) (series+continued fraction); validated against scipy 1.17.1 chi2.sf"));
            bool zero_margin = false;
            for (long long v : row_tot) if (v == 0) zero_margin = true;
            for (long long v : col_tot) if (v == 0) zero_margin = true;
            const int df = static_cast<int>((R - 1) * (C - 1));
            if (zero_margin) {
                cj.set("expected", Json::null());
                cj.set("chi2", Json::null());
                cj.set("df", Json::null());
                cj.set("p_value", Json::null());
                cj.set("reject_h0_at_0.05", Json::null());
                cj.set("small_expected", Json::null());
                cj.set("expected_lt_5_cells", Json::null());
                cj.set("expected_lt_1_cells", Json::null());
                cj.set("status", Json::string("not_computable"));
                cj.set("reason_code", Json::string("ZERO_MARGINAL"));
                cj.set("warnings", Json::array());
                cj.set("note", Json::string("存在零边际（某行或某列合计为 0），不计算期望频数/χ²/p；列联表保留"));
            } else if (df == 0) {
                cj.set("expected", Json::null());
                cj.set("chi2", Json::null());
                cj.set("df", Json::integer(0));
                cj.set("p_value", Json::null());
                cj.set("reject_h0_at_0.05", Json::null());
                cj.set("small_expected", Json::null());
                cj.set("expected_lt_5_cells", Json::null());
                cj.set("expected_lt_1_cells", Json::null());
                cj.set("status", Json::string("not_applicable"));
                cj.set("reason_code", Json::string("DF_ZERO"));
                Json wjs = Json::array();
                wjs.push(Json::string("W_CHI2_NOT_APPLICABLE"));
                cj.set("warnings", wjs);
                cj.set("note", Json::string("1×C 或 R×1 列联表 df=0，不适用独立性检验"));
                Json d = Json::object();
                d.set("table_id", Json::string(table_id));
                warns.add("W_CHI2_NOT_APPLICABLE", "列联表 df=0，不适用卡方独立性检验", d);
            } else {
                vector<vector<double>> exp(R, vector<double>(C, 0.0));
                double chi2 = 0.0;
                int lt5 = 0, lt1 = 0;
                for (size_t r = 0; r < R; ++r) {
                    for (size_t c = 0; c < C; ++c) {
                        double e = static_cast<double>(row_tot[r]) * static_cast<double>(col_tot[c]) / static_cast<double>(n);
                        exp[r][c] = e;
                        double diff = static_cast<double>(obs[r][c]) - e;
                        chi2 += diff * diff / e;
                        if (e > 0.0 && e < 5.0) ++lt5;
                        if (e > 0.0 && e < 1.0) ++lt1;
                    }
                }
                double p = chi2_sf(chi2, df);
                Json expj = Json::array();
                for (size_t r = 0; r < R; ++r) {
                    Json row = Json::array();
                    for (size_t c = 0; c < C; ++c) row.push(Json::number(exp[r][c]));
                    expj.push(row);
                }
                Json wjs = Json::array();
                if (lt5 > 0) wjs.push(Json::string("W_SMALL_EXPECTED"));
                if (lt1 > 0) wjs.push(Json::string("W_EXPECTED_LT_1"));
                cj.set("expected", expj);
                cj.set("chi2", Json::number(chi2));
                cj.set("df", Json::integer(df));
                cj.set("p_value", Json::number(p));
                cj.set("reject_h0_at_0.05", Json::boolean(p < alpha_sig));
                cj.set("small_expected", Json::boolean(lt5 > 0));
                cj.set("expected_lt_5_cells", Json::integer(lt5));
                cj.set("expected_lt_1_cells", Json::integer(lt1));
                cj.set("status", Json::string("ok"));
                cj.set("reason_code", Json::null());
                cj.set("warnings", wjs);
                cj.set("note", Json::string("Pearson χ² 未作连续性校正；要求独立观测；期望频数过小或零边际时结论需谨慎；相关不等于因果"));
                if (lt5 > 0) {
                    Json d = Json::object();
                    d.set("table_id", Json::string(table_id));
                    d.set("expected_lt_5_cells", Json::integer(lt5));
                    d.set("expected_lt_1_cells", Json::integer(lt1));
                    warns.add("W_SMALL_EXPECTED", "卡方检验存在期望频数小于 5 的格子，p 值仅作近似参考", d);
                }
                if (lt1 > 0) {
                    Json d = Json::object();
                    d.set("table_id", Json::string(table_id));
                    d.set("expected_lt_1_cells", Json::integer(lt1));
                    warns.add("W_EXPECTED_LT_1", "卡方检验存在期望频数小于 1 的格子，建议合并类别或使用精确检验", d);
                }
            }
            Json premise = Json::object();
            premise.set("independent_observations", Json::string("assumed_by_design (single response per record)"));
            premise.set("expected_counts_checked", Json::boolean(!zero_margin && df > 0));
            premise.set("zero_marginals", Json::boolean(zero_margin));
            cj.set("premise_checks", premise);
            chi_list.push(cj);
        }
    }

    // ---------- assemble results ----------
    results = Json::object();
    Json ps = Json::object();
    ps.set("column_count", Json::integer(static_cast<long long>(ncol)));
    ps.set("record_count", Json::integer(static_cast<long long>(nrec)));
    Json cids = Json::array();
    for (const auto& c : D.columns) cids.push(Json::string(c.column_id));
    ps.set("column_ids", cids);
    ps.set("record_ids", json_str_array(rids));
    results.set("preview_summary", ps);

    Json flow = Json::object();
    flow.set("total", Json::integer(static_cast<long long>(nrec)));
    flow.set("active", Json::integer(active_count));
    flow.set("excluded", Json::integer(static_cast<long long>(excluded_ids.size())));
    flow.set("pending_review", Json::integer(static_cast<long long>(pending_ids.size())));
    flow.set("excluded_ids", json_str_array(excluded_ids));
    flow.set("active_ids", json_str_array(active_ids));
    flow.set("waiting_review_ids", json_str_array(pending_ids));
    results.set("sample_flow", flow);

    Json scr = Json::object();
    scr.set("rules", rule_list);
    scr.set("rule_hits", rule_hits);
    scr.set("hit_records_distinct", json_str_array(hit_vec));
    scr.set("pending_review_count", Json::integer(static_cast<long long>(pending_ids.size())));
    Json rv = Json::object();
    rv.set("excluded_ids", json_str_array(excluded_ids));
    rv.set("pending_ids", json_str_array(pending_ids));
    rv.set("applied_actions", applied_actions);
    rv.set("policy", Json::string("manual_review_required"));
    rv.set("note", Json::string("同一问卷命中多规则按记录 ID 去重；原始答卷不改写，排除/撤销为复核状态"));
    scr.set("review_state", rv);
    scr.set("skip_rules", skip_rules_json);
    results.set("screening", scr);

    Json coding = Json::object();
    coding.set("reverse_scores", reverse_scores);
    coding.set("multi_select", multi_json);
    results.set("coding", coding);

    results.set("value_state_counts", value_state_counts);
    results.set("frequencies", frequencies);
    results.set("descriptive", descriptive);
    results.set("reliability_alpha", alpha_json);
    results.set("crosstabs", crosstabs);
    results.set("chi_square", chi_list);

    // ---------- analysis meta / cache fingerprint ----------
    std::string seed = std::string(kSchemaVersion) + "|" + kProductVersion + "|" + in.input_sha256 + "|" +
                       D.source_sha256 + "|" + D.dictionary_version + "|" + in.engine_id + "|" + in.config_id + "|" +
                       in.review_log_sha256;
    Json meta = Json::object();
    meta.set("cache_key", Json::string(sha256_hex(seed)));
    meta.set("cache_invalidation", Json::string("cache_key covers input sha256, dictionary sha256 + dictionary_version, engine/config, review log sha256; CLI recomputes every run (stateless, no stale cache); GUI caches must key on cache_key"));
    meta.set("product_version", Json::string(kProductVersion));
    meta.set("schema_version", Json::string(kSchemaVersion));
    meta.set("input_sha256", Json::string(in.input_sha256));
    meta.set("dictionary_sha256", Json::string(D.source_sha256));
    meta.set("dictionary_version", Json::string(D.dictionary_version));
    meta.set("engine_id", Json::string(in.engine_id));
    meta.set("config_id", Json::string(in.config_id));
    meta.set("review_log_sha256", Json::string(in.review_log_sha256));
    meta.set("quantile_method", Json::string("type7_linear"));
    meta.set("quantile_storage_note", Json::string("type 7 exact quantiles keep a sorted copy of the full column (O(n) extra memory); no streaming approximation"));
    meta.set("variance", Json::string("sample_n_minus_1"));
    meta.set("significance_alpha", Json::number(alpha_sig));
    Json tol = Json::object();
    tol.set("counts_and_ids", Json::string("exact"));
    tol.set("floats", Json::string("|actual-expected| <= 1e-9 * max(1,|expected|) on unrounded values"));
    meta.set("tolerances", tol);
    results.set("analysis_meta", meta);

    warnings_out = Json::array();
    for (const auto& w : warns.items) warnings_out.push(w);
    return true;
}

} // namespace statflow
