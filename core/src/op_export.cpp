#include "ops.h"
#include "events.h"
#include "support/util.h"
#include "support/sha256.h"
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace statflow {
namespace {

// ---------------- escaping & formatting ----------------

std::string esc(const std::string& s) {
    std::string o;
    o.reserve(s.size() + 16);
    for (char c : s) {
        switch (c) {
            case '&': o += "&amp;"; break;
            case '<': o += "&lt;"; break;
            case '>': o += "&gt;"; break;
            case '"': o += "&quot;"; break;
            case '\'': o += "&#x27;"; break;
            default: o.push_back(c); break;
        }
    }
    return o;
}

std::string num_to_string(double v) {
    if (!std::isfinite(v)) return "null";
    char buf[64];
    auto res = std::to_chars(buf, buf + sizeof(buf), v);
    if (res.ec == std::errc()) {
        std::string s(buf, res.ptr);
        if (s.find('.') == std::string::npos && s.find('e') == std::string::npos &&
            s.find('E') == std::string::npos) {
            s += ".0";
        }
        return s;
    }
    std::snprintf(buf, sizeof(buf), "%.17g", v);
    return std::string(buf);
}

// Plain text rendering of a JSON value (strings are returned raw; caller escapes them).
std::string fmt_val(const Json& v) {
    switch (v.type) {
        case Json::Type::Null: return "null";
        case Json::Type::Bool: return v.bval ? "true" : "false";
        case Json::Type::Int: return std::to_string(v.ival);
        case Json::Type::Double: return num_to_string(v.dval);
        case Json::Type::String: return v.sval;
        default: return v.dump(false);
    }
}

const Json* fld(const Json& o, const std::string& k) {
    return (o.is_object()) ? o.find(k) : nullptr;
}

std::string gstr(const Json& o, const std::string& k, const std::string& def = "") {
    const Json* p = fld(o, k);
    return (p && p->is_string()) ? p->sval : def;
}

std::string cell_text(const Json* p) {
    return p ? esc(fmt_val(*p)) : "null";
}

std::string cell_text(const Json& v) {
    return esc(fmt_val(v));
}

const Json& null_obj() {
    static const Json kNull;
    return kNull;
}

std::string safe_text(const Json* p) {
    return cell_text(p ? *p : null_obj());
}

std::string basename_of_path(const std::string& p) {
    size_t q = p.find_last_of("\\/");
    return q == std::string::npos ? p : p.substr(q + 1);
}

std::string utf8_trunc(const std::string& s, size_t max_cp) {
    size_t cp = 0, i = 0;
    while (i < s.size() && cp < max_cp) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t step = 1;
        if (c >= 0xF0) step = 4;
        else if (c >= 0xE0) step = 3;
        else if (c >= 0xC0) step = 2;
        if (i + step > s.size()) step = 1;
        i += step;
        ++cp;
    }
    if (i >= s.size()) return s;
    return s.substr(0, i) + "…";
}

std::string join_strings(const Json* arr, size_t max_items) {
    if (!arr || !arr->is_array()) return std::string();
    std::string out;
    const size_t n = arr->arr.size();
    const size_t lim = std::min(n, max_items);
    for (size_t i = 0; i < lim; ++i) {
        if (arr->arr[i].is_string()) {
            if (i) out += ", ";
            out += arr->arr[i].sval;
        }
    }
    if (n > max_items) out += " …（共 " + std::to_string(n) + " 个）";
    return out;
}

std::string kv_table(const std::vector<std::pair<std::string, std::string>>& rows) {
    std::string h = "<table class=\"kv\"><tbody>\n";
    for (const auto& r : rows) {
        h += "<tr><th>" + esc(r.first) + "</th><td>" + esc(r.second) + "</td></tr>\n";
    }
    h += "</tbody></table>\n";
    return h;
}

// ---------------- inline SVG charts ----------------

struct BarItem {
    std::string label;
    double value = 0.0;
    std::string right;
};

std::string svg_bars(const std::string& caption, const std::vector<BarItem>& items) {
    if (items.empty()) return std::string();
    double maxv = 0.0;
    for (const auto& it : items) if (it.value > maxv) maxv = it.value;
    if (!(maxv > 0.0)) maxv = 1.0;
    const int W = 720;
    const int left = 200, right = 150, row_h = 26, top = 6;
    const int bar_area = W - left - right - 14;
    const int H = top + static_cast<int>(items.size()) * row_h + 6;
    std::string h;
    h += "<div class=\"chart-title\">" + esc(caption) + "</div>\n";
    h += "<svg class=\"chart\" viewBox=\"0 0 " + std::to_string(W) + " " + std::to_string(H) +
         "\" width=\"" + std::to_string(W) + "\" height=\"" + std::to_string(H) +
         "\" role=\"img\" aria-label=\"" + esc(caption) + "\">\n";
    h += "<rect x=\"0\" y=\"0\" width=\"" + std::to_string(W) + "\" height=\"" + std::to_string(H) +
         "\" fill=\"#ffffff\"/>\n";
    for (size_t i = 0; i < items.size(); ++i) {
        const BarItem& it = items[i];
        int y = top + static_cast<int>(i) * row_h;
        double ratio = it.value / maxv;
        if (ratio < 0.0) ratio = 0.0;
        if (ratio > 1.0) ratio = 1.0;
        int bw = static_cast<int>(bar_area * ratio);
        if (bw < 2 && it.value > 0.0) bw = 2;
        h += "<text x=\"4\" y=\"" + std::to_string(y + 17) + "\" class=\"svg-label\">" +
             esc(utf8_trunc(it.label, 22)) + "</text>\n";
        h += "<rect x=\"" + std::to_string(left) + "\" y=\"" + std::to_string(y + 5) +
             "\" width=\"" + std::to_string(bar_area) + "\" height=\"16\" rx=\"2\" fill=\"#eef2f7\"/>\n";
        if (bw > 0) {
            h += "<rect x=\"" + std::to_string(left) + "\" y=\"" + std::to_string(y + 5) +
                 "\" width=\"" + std::to_string(bw) + "\" height=\"16\" rx=\"2\" fill=\"#2f6fed\"/>\n";
        }
        h += "<text x=\"" + std::to_string(left + bar_area + 8) + "\" y=\"" + std::to_string(y + 17) +
             "\" class=\"svg-value\">" + esc(it.right) + "</text>\n";
    }
    h += "</svg>\n";
    return h;
}

struct RangeItem {
    std::string label;
    bool ok = false;
    bool all_equal = false;
    double min = 0, q1 = 0, med = 0, q3 = 0, max = 0;
    bool has_mean = false;
    double mean = 0;
};

std::string svg_ranges(const std::string& caption, const std::vector<RangeItem>& items) {
    bool any = false;
    for (const auto& it : items) if (it.ok) any = true;
    if (!any) return std::string();
    const int W = 720, left = 190, right = 120, row_h = 52, top = 10;
    const int axis_x0 = left, axis_w = W - left - right - 10;
    const int H = top + static_cast<int>(items.size()) * row_h + 14;
    std::string h;
    h += "<div class=\"chart-title\">" + esc(caption) + "</div>\n";
    h += "<svg class=\"chart\" viewBox=\"0 0 " + std::to_string(W) + " " + std::to_string(H) +
         "\" width=\"" + std::to_string(W) + "\" height=\"" + std::to_string(H) +
         "\" role=\"img\" aria-label=\"" + esc(caption) + "\">\n";
    h += "<rect x=\"0\" y=\"0\" width=\"" + std::to_string(W) + "\" height=\"" + std::to_string(H) +
         "\" fill=\"#ffffff\"/>\n";
    for (size_t i = 0; i < items.size(); ++i) {
        const RangeItem& it = items[i];
        int y = top + static_cast<int>(i) * row_h;
        h += "<text x=\"4\" y=\"" + std::to_string(y + 24) + "\" class=\"svg-label\">" +
             esc(utf8_trunc(it.label, 20)) + "</text>\n";
        h += "<line x1=\"" + std::to_string(axis_x0) + "\" y1=\"" + std::to_string(y + 22) +
             "\" x2=\"" + std::to_string(axis_x0 + axis_w) + "\" y2=\"" + std::to_string(y + 22) +
             "\" stroke=\"#d9e0ea\" stroke-width=\"1\"/>\n";
        if (!it.ok) {
            h += "<text x=\"" + std::to_string(axis_x0) + "\" y=\"" + std::to_string(y + 18) +
                 "\" class=\"svg-note\">不可算（n = 0 或缺少统计量）</text>\n";
            continue;
        }
        if (it.all_equal || !(it.max > it.min)) {
            int cx = axis_x0 + axis_w / 2;
            h += "<circle cx=\"" + std::to_string(cx) + "\" cy=\"" + std::to_string(y + 22) +
                 "\" r=\"4\" fill=\"#2f6fed\"/>\n";
            h += "<text x=\"" + std::to_string(cx + 8) + "\" y=\"" + std::to_string(y + 18) +
                 "\" class=\"svg-note\">全部相同：" + esc(num_to_string(it.min)) + "</text>\n";
            continue;
        }
        auto px = [&](double v) -> int {
            double t = (v - it.min) / (it.max - it.min);
            if (t < 0.0) t = 0.0;
            if (t > 1.0) t = 1.0;
            return axis_x0 + static_cast<int>(t * axis_w);
        };
        int xmin = px(it.min), xq1 = px(it.q1), xmed = px(it.med), xq3 = px(it.q3), xmax = px(it.max);
        h += "<line x1=\"" + std::to_string(xmin) + "\" y1=\"" + std::to_string(y + 22) +
             "\" x2=\"" + std::to_string(xmax) + "\" y2=\"" + std::to_string(y + 22) +
             "\" stroke=\"#2f6fed\" stroke-width=\"2\"/>\n";
        h += "<line x1=\"" + std::to_string(xmin) + "\" y1=\"" + std::to_string(y + 15) +
             "\" x2=\"" + std::to_string(xmin) + "\" y2=\"" + std::to_string(y + 29) +
             "\" stroke=\"#2f6fed\" stroke-width=\"2\"/>\n";
        h += "<line x1=\"" + std::to_string(xmax) + "\" y1=\"" + std::to_string(y + 15) +
             "\" x2=\"" + std::to_string(xmax) + "\" y2=\"" + std::to_string(y + 29) +
             "\" stroke=\"#2f6fed\" stroke-width=\"2\"/>\n";
        int bw = std::max(2, xq3 - xq1);
        h += "<rect x=\"" + std::to_string(xq1) + "\" y=\"" + std::to_string(y + 13) + "\" width=\"" +
             std::to_string(bw) + "\" height=\"18\" rx=\"3\" fill=\"#cfe0ff\" stroke=\"#2f6fed\" stroke-width=\"1\"/>\n";
        h += "<line x1=\"" + std::to_string(xmed) + "\" y1=\"" + std::to_string(y + 11) +
             "\" x2=\"" + std::to_string(xmed) + "\" y2=\"" + std::to_string(y + 33) +
             "\" stroke=\"#14418a\" stroke-width=\"2\"/>\n";
        if (it.has_mean) {
            int xm = px(it.mean);
            h += "<circle cx=\"" + std::to_string(xm) + "\" cy=\"" + std::to_string(y + 22) +
                 "\" r=\"3\" fill=\"#e07a1f\"/>\n";
        }
        h += "<text x=\"" + std::to_string(xmax + 6) + "\" y=\"" + std::to_string(y + 40) +
             "\" class=\"svg-note\">" + esc(num_to_string(it.max)) + "</text>\n";
        h += "<text x=\"" + std::to_string(xmin) + "\" y=\"" + std::to_string(y + 40) +
             "\" class=\"svg-note\" text-anchor=\"end\" dx=\"-4\">" + esc(num_to_string(it.min)) + "</text>\n";
    }
    h += "</svg>\n";
    return h;
}

// ---------------- section renderers ----------------

std::string render_meta(const Json& root, const std::string& export_request_id,
                        const std::string& export_time, const std::string& export_ms_token) {
    const Json* input = fld(root, "input");
    const Json* dict = fld(root, "dictionary");
    const Json* eng = fld(root, "engine");
    const Json* req = fld(root, "request");
    const Json* prod_p = fld(root, "producer");
    const Json& prod = prod_p ? *prod_p : null_obj();
    const Json* results = fld(root, "results");
    const Json* meta = (results && results->is_object()) ? results->find("analysis_meta") : nullptr;
    std::string h;
    h += "<section id=\"meta\">\n<h2>报告与输入指纹</h2>\n";
    h += "<table class=\"kv\"><tbody>\n";
    h += "<tr><th>报告生成时间（UTC）</th><td>" + esc(export_time) + "</td></tr>\n";
    h += "<tr><th>分析结果生成时间（UTC）</th><td>" + esc(gstr(root, "generated_at_utc")) + "</td></tr>\n";
    h += "<tr><th>导出请求 ID / 分析请求 ID</th><td>" + esc(export_request_id) + " / " +
         esc(gstr(root, "request_id")) + "</td></tr>\n";
    h += "<tr><th>产品与协议</th><td>" + esc(gstr(prod, "name")) + " " + esc(gstr(prod, "version")) +
         "（" + esc(gstr(root, "schema_version")) + "，producer=" + esc(gstr(prod, "role")) + "）</td></tr>\n";
    if (eng) {
        h += "<tr><th>引擎</th><td>" + esc(gstr(*eng, "engine_id")) + " · " + esc(gstr(*eng, "name")) +
             " · 配置 " + esc(gstr(*eng, "config_id")) + " · 模式 " + esc(gstr(*eng, "mode")) + "</td></tr>\n";
    }
    if (input) {
        h += "<tr><th>输入文件</th><td>" + esc(basename_of_path(gstr(*req, "input"))) + "（" +
             esc(fmt_val(input->has("size_bytes") ? *input->find("size_bytes") : Json::null())) + " 字节）<br>SHA-256: <code>" +
             esc(gstr(*input, "file_sha256")) + "</code></td></tr>\n";
    }
    if (dict) {
        h += "<tr><th>题目字典</th><td>版本 " + esc(gstr(*dict, "dictionary_version")) + " · 编号列 " +
             esc(gstr(*dict, "record_id_column")) + "<br>SHA-256: <code>" + esc(gstr(*dict, "sha256")) +
             "</code></td></tr>\n";
    }
    std::string rl = gstr(*req, "review_log");
    if (!rl.empty()) {
        h += "<tr><th>复核日志</th><td>" + esc(basename_of_path(rl)) + "（SHA-256: <code>" +
             esc(gstr(*meta, "review_log_sha256", "未记录")) + "</code>）</td></tr>\n";
    } else {
        h += "<tr><th>复核日志</th><td>未使用（无人工排除/撤销动作）</td></tr>\n";
    }
    if (meta) {
        h += "<tr><th>缓存键（cache_key）</th><td><code>" + esc(gstr(*meta, "cache_key")) + "</code></td></tr>\n";
    }
    h += "<tr><th>报告导出耗时</th><td>" + esc(export_ms_token) + " ms（本机本次导出；信息性记录，不是正式性能测量）</td></tr>\n";
    h += "</tbody></table>\n";
    h += "<p class=\"hint\">隐私与安全：本报告默认不展示个人身份标识与开放回答原文（开放文本列仅统计状态）；"
         "所有题目、选项、文本与说明均按纯文本转义（&amp; &lt; &gt; &quot; &#x27;），不作为 HTML 或脚本解析。</p>\n";
    h += "</section>\n";
    return h;
}

std::string render_flow(const Json& results) {
    std::string h = "<section id=\"flow\">\n<h2>样本流转</h2>\n";
    const Json* flow = fld(results, "sample_flow");
    if (!flow || !flow->is_object()) {
        h += "<p class=\"not-executed\">未执行：分析结果中没有 sample_flow。</p>\n</section>\n";
        return h;
    }
    const Json* ptotal = fld(*flow, "total");
    const Json* pactive = fld(*flow, "active");
    const Json* pexcl = fld(*flow, "excluded");
    const Json* ppend = fld(*flow, "pending_review");
    auto numtxt = [](const Json* p) -> std::string { return p ? fmt_val(*p) : "0"; };
    h += "<div class=\"cards\">\n";
    h += "<div class=\"card\"><div class=\"card-num\">" + esc(numtxt(ptotal)) + "</div><div class=\"card-label\">回收记录（总）</div></div>\n";
    h += "<div class=\"card\"><div class=\"card-num\">" + esc(numtxt(pactive)) + "</div><div class=\"card-label\">纳入分析（有效）</div></div>\n";
    h += "<div class=\"card\"><div class=\"card-num\">" + esc(numtxt(pexcl)) + "</div><div class=\"card-label\">已确认排除</div></div>\n";
    h += "<div class=\"card\"><div class=\"card-num\">" + esc(numtxt(ppend)) + "</div><div class=\"card-label\">待复核</div></div>\n";
    h += "</div>\n";

    double vtot = ptotal && ptotal->is_number() ? (ptotal->type == Json::Type::Int ? (double)ptotal->ival : ptotal->dval) : 0;
    double vact = pactive && pactive->is_number() ? (pactive->type == Json::Type::Int ? (double)pactive->ival : pactive->dval) : 0;
    double vex = pexcl && pexcl->is_number() ? (pexcl->type == Json::Type::Int ? (double)pexcl->ival : pexcl->dval) : 0;
    double vpen = ppend && ppend->is_number() ? (ppend->type == Json::Type::Int ? (double)ppend->ival : ppend->dval) : 0;
    std::vector<BarItem> items;
    items.push_back({"回收记录 total", vtot, numtxt(ptotal)});
    items.push_back({"纳入分析 active", vact, numtxt(pactive)});
    items.push_back({"已排除 excluded", vex, numtxt(pexcl)});
    items.push_back({"待复核 pending_review", vpen, numtxt(ppend)});
    h += svg_bars("样本流转（各状态记录数）", items);

    std::string excl = join_strings(fld(*flow, "excluded_ids"), 60);
    std::string wait = join_strings(fld(*flow, "waiting_review_ids"), 60);
    h += "<p><strong>已排除问卷编号：</strong>" + (excl.empty() ? std::string("无") : "<code>" + esc(excl) + "</code>") + "</p>\n";
    h += "<p><strong>待复核问卷编号：</strong>" + (wait.empty() ? std::string("无") : "<code>" + esc(wait) + "</code>") + "</p>\n";
    const Json* aids = fld(*flow, "active_ids");
    if (aids && aids->is_array()) {
        if (aids->arr.size() <= 24) {
            std::string s = join_strings(aids, 24);
            h += "<p><strong>纳入分析的问卷编号：</strong><code>" + esc(s) + "</code></p>\n";
        } else {
            h += "<p><strong>纳入分析的问卷编号：</strong>共 " + std::to_string(aids->arr.size()) +
                 " 个（数据量较大，不在报告正文逐个列出；完整列表见分析结果 JSON）</p>\n";
        }
    }
    h += "<p class=\"desc\">样本流转为复核状态变化：原始答卷字段不被改写；排除/撤销只改变复核状态，"
         "active = total − 已排除记录数。</p>\n";
    h += "</section>\n";
    return h;
}

std::string op_symbol(const std::string& op) {
    if (op == "lt") return "<";
    if (op == "le") return "≤";
    if (op == "gt") return ">";
    if (op == "ge") return "≥";
    if (op == "eq") return "=";
    if (op == "ne") return "≠";
    return op;
}

std::string render_screening(const Json& results) {
    std::string h = "<section id=\"screening\">\n<h2>筛查规则与人工复核</h2>\n";
    const Json* scr = fld(results, "screening");
    if (!scr || !scr->is_object()) {
        h += "<p class=\"not-executed\">未执行：分析结果中没有 screening。</p>\n</section>\n";
        return h;
    }
    const Json* rules = fld(*scr, "rules");
    const Json* hits = fld(*scr, "rule_hits");
    size_t nrules = (rules && rules->is_array()) ? rules->arr.size() : 0;
    if (nrules == 0) {
        h += "<p class=\"not-executed\">未声明筛查规则（该模块未执行，待复核人数为 0）。</p>\n";
    } else {
        h += "<h3>筛查规则（阈值规则；缺失字段不触发）</h3>\n";
        h += "<table class=\"data\"><thead><tr><th>规则 ID</th><th>名称</th><th>列</th><th>条件</th><th>缺失处理</th><th>说明</th></tr></thead><tbody>\n";
        for (const auto& r : rules->arr) {
            std::string op = gstr(r, "op");
            std::string cond = esc(gstr(r, "column_id")) + " " + esc(op_symbol(op)) + " " + cell_text(fld(r, "value"));
            h += "<tr><td>" + esc(gstr(r, "rule_id")) + "</td><td>" + esc(gstr(r, "name")) + "</td><td>" +
                 esc(gstr(r, "column_id")) + "</td><td>" + cond + "</td><td>" + esc(gstr(r, "when_missing")) +
                 "</td><td>" + esc(gstr(r, "message")) + "</td></tr>\n";
        }
        h += "</tbody></table>\n";
        if (hits && hits->is_object()) {
            h += "<h3>规则命中（按全部记录评估，去重前）</h3>\n<table class=\"data\"><thead><tr><th>规则 ID</th><th>命中人数</th><th>命中问卷编号</th></tr></thead><tbody>\n";
            for (const auto& kv : hits->obj) {
                const Json& v = kv.second;
                long long cnt = v.is_array() ? (long long)v.arr.size() : 0;
                h += "<tr><td>" + esc(kv.first) + "</td><td class=\"num\">" + std::to_string(cnt) + "</td><td>" +
                     esc(join_strings(&v, 60)) + "</td></tr>\n";
            }
            h += "</tbody></table>\n";
        }
    }
    std::string distinct = join_strings(fld(*scr, "hit_records_distinct"), 60);
    h += "<p><strong>跨规则去重后的待处理记录：</strong>" + (distinct.empty() ? std::string("无") : "<code>" + esc(distinct) + "</code>") +
         "；当前仍待复核人数：<strong>" + cell_text(fld(*scr, "pending_review_count")) + "</strong>（同一问卷命中多规则只计 1 人）</p>\n";

    const Json* rv = fld(*scr, "review_state");
    if (rv && rv->is_object()) {
        const Json* acts = fld(*rv, "applied_actions");
        h += "<h3>复核决定记录</h3>\n";
        h += "<p>策略：<code>" + esc(gstr(*rv, "policy")) + "</code> · " + esc(gstr(*rv, "note")) + "</p>\n";
        if (acts && acts->is_array() && !acts->arr.empty()) {
            h += "<table class=\"data\"><thead><tr><th>序号</th><th>动作</th><th>问卷编号</th></tr></thead><tbody>\n";
            for (const auto& a : acts->arr) {
                std::string act = gstr(a, "action");
                std::string act_cn = (act == "exclude") ? "排除（exclude）" : (act == "undo" ? "撤销（undo）" : act);
                h += "<tr><td class=\"num\">" + cell_text(fld(a, "sequence")) + "</td><td>" + esc(act_cn) +
                     "</td><td><code>" + esc(gstr(a, "record_id")) + "</code></td></tr>\n";
            }
            h += "</tbody></table>\n";
        } else {
            h += "<p>未应用人工复核动作（无 exclude/undo）。</p>\n";
        }
    }
    const Json* skips = fld(*scr, "skip_rules");
    size_t nskip = (skips && skips->is_array()) ? skips->arr.size() : 0;
    if (nskip == 0) {
        h += "<h3>跳答规则</h3>\n<p class=\"not-executed\">未声明跳答规则（该模块未执行）。</p>\n";
    } else {
        h += "<h3>跳答规则（命中且字段为空 → skipped，不计漏答/不进对应分母；字段非空 → 保留原值并告警）</h3>\n";
        h += "<table class=\"data\"><thead><tr><th>规则 ID</th><th>名称</th><th>命中行数</th><th>跳过字段计数</th><th>违例数</th><th>违例样例</th><th>说明</th></tr></thead><tbody>\n";
        for (const auto& s : skips->arr) {
            std::string cnt;
            const Json* sc = fld(s, "skipped_counts");
            if (sc && sc->is_object()) {
                for (const auto& kv : sc->obj) {
                    if (!cnt.empty()) cnt += "；";
                    cnt += kv.first + "=" + fmt_val(kv.second);
                }
            }
            const Json* viol = fld(s, "violations");
            long long nv = (viol && viol->is_array()) ? (long long)viol->arr.size() : 0;
            std::string vs;
            if (viol && viol->is_array()) {
                for (size_t i = 0; i < viol->arr.size() && i < 5; ++i) {
                    if (i) vs += ", ";
                    vs += gstr(viol->arr[i], "questionnaire_id") + "/" + gstr(viol->arr[i], "column_id");
                }
                if ((long long)viol->arr.size() > 5) vs += " …";
            }
            h += "<tr><td>" + esc(gstr(s, "rule_id")) + "</td><td>" + esc(gstr(s, "name")) + "</td><td class=\"num\">" +
                 cell_text(fld(s, "met_rows")) + "</td><td>" + esc(cnt) + "</td><td class=\"num\">" +
                 std::to_string(nv) + "</td><td>" + (vs.empty() ? std::string("无") : esc(vs)) + "</td><td>—</td></tr>\n";
        }
        h += "</tbody></table>\n";
    }
    h += "</section>\n";
    return h;
}

std::string render_variables(const Json& results) {
    std::string h = "<section id=\"variables\">\n<h2>变量状态与编码</h2>\n";
    const Json* ps = fld(results, "preview_summary");
    const Json* vsc = fld(results, "value_state_counts");
    const Json* freqs = fld(results, "frequencies");
    const Json* descs = fld(results, "descriptive");
    const Json* coding = fld(results, "coding");
    const Json* ms = coding ? fld(*coding, "multi_select") : nullptr;
    const Json* rs = coding ? fld(*coding, "reverse_scores") : nullptr;

    struct VarMeta {
        std::string label, name, type;
        bool has = false;
    };
    std::map<std::string, VarMeta> meta;
    auto note_meta = [&](const std::string& cid, const std::string& label, const std::string& name, const std::string& type) {
        auto it = meta.find(cid);
        if (it == meta.end()) {
            VarMeta m;
            m.label = label;
            m.name = name;
            m.type = type;
            m.has = true;
            meta[cid] = m;
        } else if (!it->second.has) {
            it->second = VarMeta{label, name, type, true};
        }
    };
    if (freqs && freqs->is_object()) {
        for (const auto& kv : freqs->obj) note_meta(kv.first, gstr(kv.second, "label"), gstr(kv.second, "name"), gstr(kv.second, "type"));
    }
    if (descs && descs->is_array()) {
        for (const auto& d : descs->arr) note_meta(gstr(d, "column_id"), gstr(d, "label"), gstr(d, "name"), gstr(d, "type"));
    }
    if (ms && ms->is_object()) {
        for (const auto& kv : ms->obj) {
            std::string lab = gstr(kv.second, "label");
            std::string nm = gstr(kv.second, "name");
            note_meta(kv.first, lab.empty() ? nm : lab, nm, "multi_select");
        }
    }

    if (!ps || !vsc) {
        h += "<p class=\"not-executed\">未执行：缺少 preview_summary 或 value_state_counts。</p>\n</section>\n";
        return h;
    }
    h += "<h3>变量与取值状态（仅统计纳入分析的记录；状态互斥：answered / missing / skipped）</h3>\n";
    h += "<table class=\"data\"><thead><tr><th>列 ID</th><th>变量标签</th><th>名称</th><th>题型 / 说明</th><th>有效（answered）</th><th>缺失（missing）</th><th>跳答（skipped）</th><th>补充</th></tr></thead><tbody>\n";
    const Json* cids = fld(*ps, "column_ids");
    if (cids && cids->is_array()) {
        for (const auto& cv : cids->arr) {
            std::string cid = cv.sval;
            auto mit = meta.find(cid);
            std::string label = (mit != meta.end()) ? mit->second.label : "";
            std::string name = (mit != meta.end()) ? mit->second.name : "";
            std::string type = (mit != meta.end()) ? mit->second.type : "未参与统计（文本/标识列；原文默认不展示）";
            const Json* v = (vsc->is_object()) ? vsc->find(cid) : nullptr;
            std::string extra;
            if (v && v->is_object()) {
                const Json* z = fld(*v, "zero_within_answered");
                if (z) extra += "zero_within_answered=" + fmt_val(*z) + " ";
                const Json* st = fld(*v, "selected_total");
                if (st) extra += "selected_total=" + fmt_val(*st) + " ";
            }
            h += "<tr><td><code>" + esc(cid) + "</code></td><td>" + esc(label) + "</td><td>" + esc(name) +
                 "</td><td>" + esc(type) + "</td><td class=\"num\">" + cell_text(v ? fld(*v, "answered") : nullptr) +
                 "</td><td class=\"num\">" + cell_text(v ? fld(*v, "missing") : nullptr) + "</td><td class=\"num\">" +
                 cell_text(v ? fld(*v, "skipped") : nullptr) + "</td><td>" + esc(extra) + "</td></tr>\n";
        }
    }
    h += "</tbody></table>\n";

    // reverse scoring
    size_t nrev = (rs && rs->is_object()) ? rs->obj.size() : 0;
    if (nrev == 0) {
        h += "<h3>编码：反向计分</h3>\n<p class=\"not-executed\">未执行：字典未声明反向计分题。</p>\n";
    } else {
        h += "<h3>编码：反向计分（原始值保留，缺失/跳过不参与）</h3>\n";
        h += "<table class=\"data\"><thead><tr><th>列 ID</th><th>公式</th><th>原始→反向映射（人数）</th><th>已映射人数</th><th>说明</th></tr></thead><tbody>\n";
        for (const auto& kv : rs->obj) {
            std::string col = kv.first;
            const Json& r = kv.second;
            std::map<long long, std::pair<long long, long long>> mp;  // raw -> (reverse, count)
            long long n = 0;
            const Json* vals = fld(r, "values");
            if (vals && vals->is_object()) {
                for (const auto& vv : vals->obj) {
                    const Json& rec = vv.second;
                    const Json* pr = fld(rec, "raw");
                    const Json* pv = fld(rec, "reverse");
                    if (pr && pv && pr->is_number() && pv->is_number()) {
                        long long raw = pr->type == Json::Type::Int ? pr->ival : (long long)pr->dval;
                        long long rev = pv->type == Json::Type::Int ? pv->ival : (long long)pv->dval;
                        auto& e = mp[raw];
                        e.first = rev;
                        e.second++;
                        ++n;
                    }
                }
            }
            std::string mapping;
            for (const auto& e : mp) {
                if (!mapping.empty()) mapping += "；";
                mapping += std::to_string(e.first) + "→" + std::to_string(e.second.first) + "（" +
                           std::to_string(e.second.second) + "）";
            }
            h += "<tr><td><code>" + esc(col) + "</code></td><td>" + esc(gstr(r, "formula")) + "</td><td>" +
                 esc(mapping.empty() ? "无" : mapping) + "</td><td class=\"num\">" + std::to_string(n) +
                 "</td><td>" + esc(gstr(r, "note")) + "</td></tr>\n";
        }
        h += "</tbody></table>\n";
    }

    // multi-select
    size_t nms = (ms && ms->is_object()) ? ms->obj.size() : 0;
    if (nms == 0) {
        h += "<h3>编码：多选拆列</h3>\n<p class=\"not-executed\">未执行：字典未声明多选题。</p>\n";
    } else {
        h += "<h3>编码：多选拆列（个案百分比与响应百分比并列，分母不同）</h3>\n";
        for (const auto& kv : ms->obj) {
            const Json& m = kv.second;
            h += "<h4>" + esc(gstr(m, "label")) + "（<code>" + esc(gstr(m, "column_id")) + "</code>，分隔符 <code>" +
                 esc(gstr(m, "separator")) + "</code>）</h4>\n";
            h += "<p>有效填答人数：" + cell_text(fld(m, "valid_respondents_answered")) + " · 缺失：" +
                 cell_text(fld(m, "missing_respondents")) + " · 跳过：" + cell_text(fld(m, "skipped_respondents")) +
                 " · 总选择次数：" + cell_text(fld(m, "total_selections")) + " · 未声明选项 token 次数：" +
                 cell_text(fld(m, "unknown_tokens_selected")) + "</p>\n";
            const Json* den = fld(m, "denominator_rules");
            if (den && den->is_object()) {
                h += "<p class=\"desc\">分母：个案百分比 = " + esc(gstr(*den, "case_percent")) +
                     "；响应百分比 = " + esc(gstr(*den, "response_percent")) + "。</p>\n";
            }
            h += "<table class=\"data\"><thead><tr><th>选项（原始 token）</th><th>选中人数</th><th>个案百分比 %</th><th>响应百分比 %</th></tr></thead><tbody>\n";
            std::vector<BarItem> items;
            const Json* opts = fld(m, "options");
            if (opts && opts->is_object()) {
                for (const auto& okv : opts->obj) {
                    const Json& o = okv.second;
                    long long sel = 0;
                    const Json* psel = fld(o, "selected_by");
                    if (psel && psel->is_number()) sel = psel->type == Json::Type::Int ? psel->ival : (long long)psel->dval;
                    std::string cp = cell_text(fld(o, "case_percent"));
                    std::string rp = cell_text(fld(o, "response_percent"));
                    const Json* pcp = fld(o, "case_percent");
                    h += "<tr><td>" + esc(okv.first) + "</td><td class=\"num\">" + std::to_string(sel) +
                         "</td><td class=\"num\">" + cp + "</td><td class=\"num\">" + rp + "</td></tr>\n";
                    double barv = (pcp && pcp->is_number()) ? (pcp->type == Json::Type::Int ? (double)pcp->ival : pcp->dval) : (double)sel;
                    items.push_back({okv.first, barv, fmt_val(*fld(o, "selected_by")) + " 人 / 个案 " +
                                                         (pcp ? fmt_val(*pcp) : std::string("null")) + "%"});
                }
            }
            h += "</tbody></table>\n";
            h += svg_bars(gstr(m, "label") + "：各选项个案百分比（分母=有效填答人数）", items);
            h += "<p class=\"desc\">" + esc(gstr(m, "note")) + "</p>\n";
        }
    }
    h += "</section>\n";
    return h;
}

std::string render_frequencies(const Json& results) {
    std::string h = "<section id=\"frequencies\">\n<h2>单选与量表频数</h2>\n";
    const Json* freqs = fld(results, "frequencies");
    size_t n = (freqs && freqs->is_object()) ? freqs->obj.size() : 0;
    if (n == 0) {
        h += "<p class=\"not-executed\">未执行：字典中没有单选（single_choice）或量表（ordinal）题。</p>\n</section>\n";
        return h;
    }
    for (const auto& kv : freqs->obj) {
        const Json& f = kv.second;
        std::string col = gstr(f, "column_id");
        std::string title = gstr(f, "label");
        h += "<h3>" + esc(title) + "（<code>" + esc(col) + "</code> · " + esc(gstr(f, "type")) + "）</h3>\n";
        h += "<p>有效填答（分母）：<strong>" + cell_text(fld(f, "valid_answered")) + "</strong> · 缺失：" +
             cell_text(fld(f, "missing")) + " · 跳过：" + cell_text(fld(f, "skipped")) +
             " · 百分比分母 = valid_answered（有效填答）</p>\n";
        h += "<table class=\"data\"><thead><tr><th>取值</th><th>选项标签</th><th>频数</th><th>有效百分比 %</th></tr></thead><tbody>\n";
        std::vector<BarItem> items;
        const Json* cats = fld(f, "categories");
        if (cats && cats->is_array()) {
            for (const auto& c : cats->arr) {
                long long cnt = 0;
                const Json* pc = fld(c, "count");
                if (pc && pc->is_number()) cnt = pc->type == Json::Type::Int ? pc->ival : (long long)pc->dval;
                std::string lab = gstr(c, "label");
                std::string val = gstr(c, "value");
                std::string pct = cell_text(fld(c, "valid_percent"));
                h += "<tr><td>" + esc(val) + "</td><td>" + esc(lab) + "</td><td class=\"num\">" + std::to_string(cnt) +
                     "</td><td class=\"num\">" + pct + "</td></tr>\n";
                items.push_back({lab.empty() ? val : lab, (double)cnt, std::to_string(cnt) + "（" + pct + "%）"});
            }
        }
        h += "</tbody></table>\n";
        h += svg_bars(title + "：频数分布（有效填答 N=" + cell_text(fld(f, "valid_answered")) + "）", items);
    }
    h += "</section>\n";
    return h;
}

std::string render_descriptive(const Json& results) {
    std::string h = "<section id=\"descriptive\">\n<h2>描述性统计</h2>\n";
    const Json* desc = fld(results, "descriptive");
    size_t n = (desc && desc->is_array()) ? desc->arr.size() : 0;
    if (n == 0) {
        h += "<p class=\"not-executed\">未执行：字典中没有数值题（numeric_integer / numeric_decimal）。</p>\n</section>\n";
        return h;
    }
    h += "<p class=\"desc\">口径：均值与样本方差使用 Welford 在线算法，方差分母 n−1；分位数使用 type 7 线性插值（h=(n−1)p，"
         "需保留整列排序副本 O(n) 额外内存，未用流式近似）；n&lt;2 时样本方差/标准差为 null；n=0 时均值/分位数/min/max 为 null。"
         "下表 null 表示不可算，不按 0 处理。</p>\n";
    h += "<table class=\"data small\"><thead><tr><th>变量</th><th>类型</th><th>n</th><th>缺失</th><th>跳过</th><th>合计 sum</th>"
         "<th>均值 mean</th><th>样本方差</th><th>标准差</th><th>最小 min</th><th>Q1</th><th>中位数</th><th>Q3</th><th>最大 max</th></tr></thead><tbody>\n";
    std::vector<RangeItem> ranges;
    for (const auto& d : desc->arr) {
        std::string col = gstr(d, "column_id");
        std::string label = gstr(d, "label");
        h += "<tr><td>" + esc(label) + "<br><code>" + esc(col) + "</code></td><td>" + esc(gstr(d, "type")) +
             "</td>";
        const char* nums[] = {"n", "missing", "skipped", "sum", "mean", "sample_variance", "sample_sd",
                              "min", "q1", "median", "q3", "max"};
        for (const char* k : nums) {
            h += "<td class=\"num\">" + cell_text(fld(d, k)) + "</td>";
        }
        h += "</tr>\n";
        RangeItem ri;
        ri.label = label.empty() ? col : label;
        const Json* pmin = fld(d, "min");
        const Json* pq1 = fld(d, "q1");
        const Json* pmed = fld(d, "median");
        const Json* pq3 = fld(d, "q3");
        const Json* pmax = fld(d, "max");
        const Json* pmean = fld(d, "mean");
        auto tod = [](const Json* p, double& out) -> bool {
            if (!p || !p->is_number()) return false;
            out = p->type == Json::Type::Int ? (double)p->ival : p->dval;
            return true;
        };
        double vmin = 0, vq1 = 0, vmed = 0, vq3 = 0, vmax = 0;
        if (tod(pmin, vmin) && tod(pq1, vq1) && tod(pmed, vmed) && tod(pq3, vq3) && tod(pmax, vmax)) {
            ri.ok = true;
            ri.min = vmin; ri.q1 = vq1; ri.med = vmed; ri.q3 = vq3; ri.max = vmax;
            ri.all_equal = !(vmax > vmin);
            double vm = 0;
            if (tod(pmean, vm)) { ri.has_mean = true; ri.mean = vm; }
        }
        ranges.push_back(ri);
    }
    h += "</tbody></table>\n";
    h += svg_ranges("数值变量分布范围（min～max 须线；浅色盒 Q1～Q3；深色线中位数；橙点均值）", ranges);
    h += "</section>\n";
    return h;
}

std::string render_alpha(const Json& results) {
    std::string h = "<section id=\"reliability\">\n<h2>Cronbach's α 信度分析</h2>\n";
    const Json* a = fld(results, "reliability_alpha");
    if (!a || a->is_null() || !a->is_object()) {
        h += "<p class=\"not-executed\">未执行：字典未声明 reliability 题组（results.reliability_alpha 为 null）。</p>\n</section>\n";
        return h;
    }
    std::string st = gstr(*a, "status");
    h += "<p><strong>" + esc(gstr(*a, "label")) + "</strong>（<code>" + esc(gstr(*a, "scale_id")) + "</code>） · 状态：<strong>" +
         esc(st) + "</strong>";
    if (!gstr(*a, "reason_code").empty()) h += " · 原因码：<code>" + esc(gstr(*a, "reason_code")) + "</code>";
    h += "</p>\n";
    h += kv_table({{"题项数 k", fmt_val(fld(*a, "k") ? *fld(*a, "k") : Json::null())},
                   {"可用样本 n_in_file（active 记录数）", fmt_val(fld(*a, "n_in_file") ? *fld(*a, "n_in_file") : Json::null())},
                   {"α 实际使用样本 n_used", fmt_val(fld(*a, "n_used") ? *fld(*a, "n_used") : Json::null())},
                   {"因缺题排除数 n_excluded_missing", fmt_val(fld(*a, "n_excluded_missing") ? *fld(*a, "n_excluded_missing") : Json::null())},
                   {"样本规则", gstr(*a, "sample_rule")},
                   {"公式", gstr(*a, "formula")}});
    if (st == "computable") {
        const Json* al = fld(*a, "alpha");
        const Json* ax = fld(*a, "alpha_exact");
        h += "<p class=\"big-num\">α = <strong>" + cell_text(al) + "</strong>（精确有理数 <code>" + esc(ax ? fmt_val(*ax) : "null") +
             "</code>） · 总分方差 σ²_total = " + cell_text(fld(*a, "total_variance")) + "</p>\n";
        const Json* iv = fld(*a, "item_variances");
        const Json* ids = fld(*a, "item_column_ids");
        h += "<h3>题项方差（反向题已按公式转换后计分）</h3>\n<table class=\"data\"><thead><tr><th>#</th><th>题项列</th><th>样本方差 σ²ᵢ</th></tr></thead><tbody>\n";
        if (iv && iv->is_array()) {
            for (size_t i = 0; i < iv->arr.size(); ++i) {
                std::string cid = (ids && ids->is_array() && i < ids->arr.size() && ids->arr[i].is_string()) ? ids->arr[i].sval : "";
                h += "<tr><td class=\"num\">" + std::to_string(i + 1) + "</td><td><code>" + esc(cid) + "</code></td><td class=\"num\">" +
                     cell_text(iv->arr[i]) + "</td></tr>\n";
            }
        }
        h += "</tbody></table>\n";
        const Json* del = fld(*a, "deleted_item_alpha");
        if (del && del->is_object()) {
            h += "<h3>删题后 α（固定同一批完整样本，不改变 n_used）</h3>\n<table class=\"data\"><thead><tr><th>删除题项</th><th>剩余题项 α</th></tr></thead><tbody>\n";
            for (const auto& kv : del->obj) {
                h += "<tr><td><code>" + esc(kv.first) + "</code></td><td class=\"num\">" + cell_text(kv.second) + "</td></tr>\n";
            }
            h += "</tbody></table>\n";
        } else {
            h += "<p class=\"not-executed\">删题后 α：不可算（题项数或剩余总分方差不足）。</p>\n";
        }
    } else {
        std::string rc = gstr(*a, "reason_code");
        std::string expl;
        if (rc == "TOO_FEW_ITEMS") expl = "题项数少于 2（k < 2），无法计算 α。";
        else if (rc == "INSUFFICIENT_SAMPLES") expl = "α 实际使用样本少于 2（n_used < 2），无法计算样本方差。";
        else if (rc == "TOTAL_VARIANCE_ZERO") expl = "总分方差为 0（所有有效样本总分相同，可能全为常数），分母为零。";
        else expl = "不可计算。";
        h += "<p class=\"not-executed\">不可计算：<code>" + esc(rc) + "</code> — " + esc(expl) + "（α/方差列均为 null，不补 0）</p>\n";
    }
    h += "<p class=\"desc\">" + esc(gstr(*a, "note")) + " 题组完整样本固定（complete_case_fixed）；缺失题项者不进入 α 样本，删题前后使用同一批样本。</p>\n";
    h += "</section>\n";
    return h;
}

std::string matrix_html(const std::string& corner, const Json* row_labels, const Json* col_labels,
                        const Json* matrix, const Json* row_totals, const Json* col_totals) {
    std::string h = "<table class=\"data\"><thead><tr><th>" + esc(corner) + "</th>";
    if (col_labels && col_labels->is_array()) {
        for (const auto& c : col_labels->arr) h += "<th>" + cell_text(c) + "</th>";
    }
    if (row_totals) h += "<th>行合计</th>";
    h += "</tr></thead><tbody>\n";
    if (matrix && matrix->is_array()) {
        for (size_t r = 0; r < matrix->arr.size(); ++r) {
            const Json& row = matrix->arr[r];
            std::string rh = (row_labels && row_labels->is_array() && r < row_labels->arr.size()) ? cell_text(row_labels->arr[r]) : std::to_string(r + 1);
            h += "<tr><th>" + rh + "</th>";
            if (row.is_array()) {
                for (const auto& v : row.arr) h += "<td class=\"num\">" + cell_text(v) + "</td>";
            }
            if (row_totals && row_totals->is_array() && r < row_totals->arr.size()) {
                h += "<td class=\"num\">" + cell_text(row_totals->arr[r]) + "</td>";
            }
            h += "</tr>\n";
        }
    }
    if (col_totals && col_totals->is_array()) {
        h += "<tr><th>列合计</th>";
        for (const auto& v : col_totals->arr) h += "<td class=\"num\">" + cell_text(v) + "</td>";
        if (row_totals) {
            long long sum = 0;
            for (const auto& v : col_totals->arr) if (v.is_number()) sum += (v.type == Json::Type::Int ? v.ival : (long long)v.dval);
            h += "<td class=\"num\">" + std::to_string(sum) + "</td>";
        }
        h += "</tr>\n";
    }
    h += "</tbody></table>\n";
    return h;
}

std::string render_crosstabs(const Json& results) {
    std::string h = "<section id=\"crosstabs\">\n<h2>交叉分析</h2>\n";
    const Json* cts = fld(results, "crosstabs");
    size_t n = (cts && cts->is_array()) ? cts->arr.size() : 0;
    if (n == 0) {
        h += "<p class=\"not-executed\">未执行：可用单选题不足两题，无交叉表（results.crosstabs 为空）。</p>\n</section>\n";
        return h;
    }
    for (const auto& ct : cts->arr) {
        std::string tid = gstr(ct, "table_id");
        std::string rl = gstr(ct, "row_label");
        std::string cl = gstr(ct, "col_label");
        h += "<h3>" + esc(rl) + " × " + esc(cl) + "（<code>" + esc(tid) + "</code>）</h3>\n";
        h += "<p>有效成对样本 n：<strong>" + cell_text(fld(ct, "n")) + "</strong>；列联表分母为纳入且两侧有效的记录。</p>\n";
        h += "<h4>观测频数（列联表）</h4>\n";
        h += matrix_html(rl + " \\ " + cl, fld(ct, "rows"), fld(ct, "cols"), fld(ct, "observed"),
                         fld(ct, "row_totals"), fld(ct, "col_totals"));
        h += "<h4>行百分比（%，分母 = 该行合计）</h4>\n";
        h += matrix_html("行 % / 列", fld(ct, "rows"), fld(ct, "cols"), fld(ct, "row_percent"), nullptr, nullptr);
        h += "<h4>列百分比（%，分母 = 该列合计）</h4>\n";
        h += matrix_html("列 % / 行", fld(ct, "rows"), fld(ct, "cols"), fld(ct, "col_percent"), nullptr, nullptr);
        const Json* miss = fld(ct, "missing");
        if (miss && miss->is_object()) {
            h += "<p class=\"desc\">缺失与排除：行变量缺失 " + cell_text(fld(*miss, "row_missing")) + " · 列变量缺失 " +
                 cell_text(fld(*miss, "col_missing")) + " · 成对缺失 " + cell_text(fld(*miss, "pair_missing")) +
                 " · 已排除记录 " + cell_text(fld(*miss, "excluded_records")) + "。分母为 0 的百分比为 null。</p>\n";
        }
    }
    h += "</section>\n";
    return h;
}

std::string chi_warn_text(const std::string& code) {
    if (code == "W_SMALL_EXPECTED") return "存在期望频数 0<E<5 的格子，p 值仅作近似参考";
    if (code == "W_EXPECTED_LT_1") return "存在期望频数 0<E<1 的格子，建议合并类别或使用精确检验";
    if (code == "W_CHI2_NOT_APPLICABLE") return "列联表 df=0（1×C 或 R×1），不适用卡方独立性检验";
    return code;
}

std::string render_chi(const Json& results) {
    std::string h = "<section id=\"chi-square\">\n<h2>卡方独立性检验</h2>\n";
    const Json* chis = fld(results, "chi_square");
    size_t n = (chis && chis->is_array()) ? chis->arr.size() : 0;
    if (n == 0) {
        h += "<p class=\"not-executed\">未执行：可用单选题不足两题，无卡方检验（results.chi_square 为空）。</p>\n</section>\n";
        return h;
    }
    // labels lookup from crosstabs
    std::map<std::string, std::pair<std::string, std::string>> labels;
    const Json* cts = fld(results, "crosstabs");
    if (cts && cts->is_array()) {
        for (const auto& c : cts->arr) labels[gstr(c, "table_id")] = {gstr(c, "row_label"), gstr(c, "col_label")};
    }
    for (const auto& cj : chis->arr) {
        std::string tid = gstr(cj, "table_id");
        auto lit = labels.find(tid);
        std::string rl = lit != labels.end() ? lit->second.first : gstr(cj, "row_column_id");
        std::string cl = lit != labels.end() ? lit->second.second : gstr(cj, "col_column_id");
        std::string st = gstr(cj, "status");
        h += "<h3>" + esc(rl) + " × " + esc(cl) + "（<code>" + esc(tid) + "</code>） · 状态：<strong>" + esc(st) + "</strong>";
        if (!gstr(cj, "reason_code").empty()) h += " · 原因码：<code>" + esc(gstr(cj, "reason_code")) + "</code>";
        h += "</h3>\n";
        h += "<p class=\"desc\">方法：" + esc(gstr(cj, "method")) + "；连续性校正：" +
             std::string((fld(cj, "continuity_correction") && fld(cj, "continuity_correction")->is_bool() && fld(cj, "continuity_correction")->bval) ? "是（true）" : "否（false）") +
             "；显著性水平 α=" + cell_text(fld(cj, "alpha")) + "；右尾概率实现：" + esc(gstr(cj, "p_value_library")) + "</p>\n";
        const Json* pchi = fld(cj, "chi2");
        const Json* pp = fld(cj, "p_value");
        const Json* pdf = fld(cj, "df");
        const Json* prej = fld(cj, "reject_h0_at_0.05");
        std::string rej_txt = "不可算（null）";
        if (prej && prej->is_bool()) rej_txt = prej->bval ? "是（p < α）" : "否（p ≥ α）";
        h += "<table class=\"kv\"><tbody>\n";
        h += "<tr><th>n（有效成对样本）</th><td>" + cell_text(fld(cj, "n")) + "</td></tr>\n";
        h += "<tr><th>χ² 统计量</th><td>" + cell_text(pchi) + "</td></tr>\n";
        h += "<tr><th>自由度 df</th><td>" + cell_text(pdf) + "</td></tr>\n";
        h += "<tr><th>p 值（右尾）</th><td>" + cell_text(pp) + "</td></tr>\n";
        h += "<tr><th>是否拒绝 H0（p &lt; α）</th><td>" + esc(rej_txt) + "</td></tr>\n";
        h += "<tr><th>small_expected</th><td>" + cell_text(fld(cj, "small_expected")) + "（期望频数 &lt; 5 的格子数：" +
             cell_text(fld(cj, "expected_lt_5_cells")) + "；&lt; 1 的格子数：" + cell_text(fld(cj, "expected_lt_1_cells")) + "）</td></tr>\n";
        h += "<tr><th>说明</th><td>" + esc(gstr(cj, "note")) + "</td></tr>\n";
        h += "</tbody></table>\n";
        const Json* exp = fld(cj, "expected");
        if (exp && exp->is_array()) {
            h += "<h4>期望频数 E（E_ij = 行合计×列合计 / n）</h4>\n";
            h += matrix_html("观测行 \\ 列", fld(cj, "rows"), fld(cj, "cols"), exp, nullptr, nullptr);
        } else {
            h += "<p class=\"not-executed\">期望频数：null（不可算；保留列联表，不计算 χ²/p）。</p>\n";
        }
        const Json* wj = fld(cj, "warnings");
        if (wj && wj->is_array() && !wj->arr.empty()) {
            h += "<p><strong>警告：</strong>";
            for (size_t i = 0; i < wj->arr.size(); ++i) {
                if (i) h += "；";
                std::string code = wj->arr[i].is_string() ? wj->arr[i].sval : fmt_val(wj->arr[i]);
                h += "<code>" + esc(code) + "</code>（" + esc(chi_warn_text(code)) + "）";
            }
            h += "</p>\n";
        } else {
            h += "<p><strong>警告：</strong>无（期望频数前提检查未见异常或检验不可算）。</p>\n";
        }
        const Json* pc = fld(cj, "premise_checks");
        if (pc && pc->is_object()) {
            h += "<h4>前提与条件检查</h4>\n<table class=\"kv\"><tbody>\n";
            for (const auto& kv : pc->obj) {
                h += "<tr><th>" + esc(kv.first) + "</th><td>" + cell_text(kv.second) + "</td></tr>\n";
            }
            h += "</tbody></table>\n";
        }
        h += "<p class=\"desc\">前提：独立观测（每条记录单次作答）为设计假设；期望频数已检查；相关不等于因果；"
             "条件不足时保留表格并提示限制，不把关联解释为因果。本报告中的卡方样例仅用于算法验证。</p>\n";
    }
    h += "</section>\n";
    return h;
}

std::string render_warnings(const Json& root) {
    std::string h = "<section id=\"warnings\">\n<h2>分析警告</h2>\n";
    const Json* warns = fld(root, "warnings");
    if (!warns || !warns->is_array() || warns->arr.empty()) {
        h += "<p>无分析警告。</p>\n</section>\n";
        return h;
    }
    h += "<table class=\"data\"><thead><tr><th>#</th><th>警告码</th><th>说明</th><th>详情</th></tr></thead><tbody>\n";
    size_t i = 0;
    for (const auto& w : warns->arr) {
        ++i;
        const Json* det = fld(w, "details");
        std::string ds = det ? det->dump(false) : std::string("");
        h += "<tr><td class=\"num\">" + std::to_string(i) + "</td><td><code>" + esc(gstr(w, "code")) + "</code></td><td>" +
             esc(gstr(w, "message")) + "</td><td class=\"mono\">" + esc(ds) + "</td></tr>\n";
    }
    h += "</tbody></table>\n</section>\n";
    return h;
}

std::string render_processing(const Json& root, const Json& results, const std::string& export_ms_token,
                              const std::string& export_time) {
    std::string h = "<section id=\"processing\">\n<h2>处理记录与耗时</h2>\n";
    const Json* meta = fld(results, "analysis_meta");
    const Json* ps = fld(results, "preview_summary");
    const Json* eng = fld(root, "engine");
    const Json* dict = fld(root, "dictionary");
    const Json* freqs = fld(results, "frequencies");
    const Json* desc = fld(results, "descriptive");
    const Json* cts = fld(results, "crosstabs");
    const Json* chis = fld(results, "chi_square");
    const Json* scr = fld(results, "screening");
    const Json* coding = fld(results, "coding");
    const Json* alpha = fld(results, "reliability_alpha");

    size_t nfreq = (freqs && freqs->is_object()) ? freqs->obj.size() : 0;
    size_t ndesc = (desc && desc->is_array()) ? desc->arr.size() : 0;
    size_t nct = (cts && cts->is_array()) ? cts->arr.size() : 0;
    size_t nchi = (chis && chis->is_array()) ? chis->arr.size() : 0;
    size_t nrules = 0, nskip = 0, nactions = 0, nrev = 0, nms = 0;
    if (scr && scr->is_object()) {
        const Json* r = fld(*scr, "rules");
        if (r && r->is_array()) nrules = r->arr.size();
        const Json* s = fld(*scr, "skip_rules");
        if (s && s->is_array()) nskip = s->arr.size();
        const Json* rv = fld(*scr, "review_state");
        if (rv) {
            const Json* a = fld(*rv, "applied_actions");
            if (a && a->is_array()) nactions = a->arr.size();
        }
    }
    if (coding && coding->is_object()) {
        const Json* r = fld(*coding, "reverse_scores");
        if (r && r->is_object()) nrev = r->obj.size();
        const Json* m = fld(*coding, "multi_select");
        if (m && m->is_object()) nms = m->obj.size();
    }
    bool alpha_exec = (alpha && alpha->is_object());
    long long nrec = 0, ncol = 0;
    if (ps && ps->is_object()) {
        const Json* pr = fld(*ps, "record_count");
        const Json* pc = fld(*ps, "column_count");
        if (pr && pr->is_number()) nrec = pr->type == Json::Type::Int ? pr->ival : (long long)pr->dval;
        if (pc && pc->is_number()) ncol = pc->type == Json::Type::Int ? pc->ival : (long long)pc->dval;
    }
    h += "<h3>模块执行状态（仅实际执行过的模块进入统计与图表）</h3>\n";
    h += "<table class=\"data\"><thead><tr><th>模块</th><th>状态</th><th>说明 / 证据</th></tr></thead><tbody>\n";
    auto mrow = [&](const std::string& mod, const std::string& status, const std::string& info) {
        h += "<tr><td>" + esc(mod) + "</td><td>" + esc(status) + "</td><td>" + esc(info) + "</td></tr>\n";
    };
    mrow("读取与解析（引擎）", "已执行",
         (eng ? gstr(*eng, "engine_id") + " · " + gstr(*eng, "name") + " · " + gstr(*eng, "config_id") + " · " + gstr(*eng, "mode")
              : std::string("引擎信息缺失")) +
             " · 读取逻辑记录 " + std::to_string(nrec) + " 条 × " + std::to_string(ncol) + " 列");
    mrow("题目字典校验", "已执行", dict ? "版本 " + gstr(*dict, "dictionary_version") + "，SHA-256 " + gstr(*dict, "sha256") : "字典信息缺失");
    mrow("人工复核与筛查规则", "已执行", "筛查规则 " + std::to_string(nrules) + " 条；跳答规则 " + std::to_string(nskip) +
                                        " 条；人工复核动作 " + std::to_string(nactions) + " 条");
    mrow("编码（反向计分 / 多选拆列）", (nrev || nms) ? "已执行" : "未执行",
         "反向计分题 " + std::to_string(nrev) + " 个；多选题 " + std::to_string(nms) + " 个");
    mrow("单选与量表频数", nfreq ? "已执行" : "未执行", "题目数 " + std::to_string(nfreq));
    mrow("描述性统计", ndesc ? "已执行" : "未执行", "数值变量 " + std::to_string(ndesc) + " 个（Welford n−1；type 7 精确分位数）");
    mrow("Cronbach's α 信度", alpha_exec ? "已执行" : "未执行",
         alpha_exec ? ("状态 " + gstr(*alpha, "status") + "，k=" + safe_text(fld(*alpha, "k")) +
                       "，n_used=" + safe_text(fld(*alpha, "n_used")))
                    : "字典未声明 reliability 题组");
    mrow("交叉分析", nct ? "已执行" : "未执行", "交叉表 " + std::to_string(nct) + " 张");
    mrow("卡方独立性检验", nchi ? "已执行" : "未执行", "检验项 " + std::to_string(nchi) + " 项（Pearson χ²，无连续性校正）");
    mrow("离线 HTML 报告导出", "已执行", "本文件；耗时 " + export_ms_token + " ms");
    h += "</tbody></table>\n";

    std::string analysis_ms = "未记录（旧版分析结果无该字段）";
    if (meta && meta->is_object()) {
        const Json* p = fld(*meta, "analysis_elapsed_ms");
        if (p && p->is_number()) analysis_ms = fmt_val(*p);
    }
    h += "<h3>耗时与时间</h3>\n";
    h += "<table class=\"kv\"><tbody>\n";
    h += "<tr><th>分析耗时（analysis_elapsed_ms）</th><td>" + esc(analysis_ms) + " ms（读取 + 字典校验 + 统计，本机本次）</td></tr>\n";
    h += "<tr><th>报告导出耗时（export）</th><td>" + esc(export_ms_token) + " ms（本机本次，信息性记录）</td></tr>\n";
    h += "<tr><th>分析结果生成时间（UTC）</th><td>" + esc(gstr(root, "generated_at_utc")) + "</td></tr>\n";
    h += "<tr><th>报告生成时间（UTC）</th><td>" + esc(export_time) + "</td></tr>\n";
    h += "</tbody></table>\n";
    h += "<p class=\"desc\">以上耗时只是本次运行的信息性记录（不是正式性能测量，也不进入性能实验室排名）。"
         "不同引擎、不同机器与不同输入下的耗时不可直接比较。</p>\n";

    if (meta && meta->is_object()) {
        h += "<h3>指纹与口径</h3>\n<table class=\"kv\"><tbody>\n";
        const char* keys[] = {"cache_key", "input_sha256", "dictionary_sha256", "dictionary_version", "engine_id",
                              "config_id", "review_log_sha256", "product_version", "schema_version",
                              "quantile_method", "variance", "significance_alpha"};
        for (const char* k : keys) {
            const Json* p = fld(*meta, k);
            if (p) h += "<tr><th>" + esc(k) + "</th><td>" + cell_text(*p) + "</td></tr>\n";
        }
        const Json* tol = fld(*meta, "tolerances");
        if (tol) h += "<tr><th>tolerances</th><td>" + esc(tol->dump(false)) + "</td></tr>\n";
        h += "</tbody></table>\n";
    }
    const Json* cev = fld(root, "call_evidence");
    if (cev && !cev->is_null()) {
        h += "<h3>引擎调用证据（call_evidence）</h3>\n<pre class=\"code\">" + esc(cev->dump(true)) + "</pre>\n";
    }
    h += "</section>\n";
    return h;
}

// ---------------- full document ----------------

std::string build_html_impl(const Json& root, const std::string& export_request_id,
                            const std::string& export_time, const std::string& export_ms_token) {
    const Json* res_p = fld(root, "results");
    Json results = res_p ? *res_p : Json::object();
    std::string h;
    h.reserve(32768);
    h += "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n";
    h += "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n";
    h += "<title>StatFlow 问卷分析报告（" + esc(gstr(root, "request_id")) + "）</title>\n";
    h += "<style>\n";
    h += ":root{--ink:#1f2937;--muted:#5b6777;--line:#d9e0ea;--bg:#f5f7fb;--card:#ffffff;--accent:#2f6fed;--warn:#b45309;}\n";
    h += "*{box-sizing:border-box}\n";
    h += "html,body{margin:0;padding:0;background:var(--bg);color:var(--ink);}\n";
    h += "body{font-family:\"Microsoft YaHei\",\"PingFang SC\",\"Noto Sans CJK SC\",\"Segoe UI\",Arial,sans-serif;line-height:1.6;font-size:14px;}\n";
    h += ".page{max-width:980px;margin:0 auto;padding:28px 26px 40px;background:var(--card);}\n";
    h += "header{border-bottom:2px solid var(--accent);padding-bottom:12px;margin-bottom:18px;}\n";
    h += "header h1{margin:0 0 4px;font-size:26px;letter-spacing:.5px;}\n";
    h += ".subtitle{margin:0;color:var(--muted);font-size:13px;}\n";
    h += "h2{font-size:19px;margin:26px 0 10px;padding-left:10px;border-left:4px solid var(--accent);}\n";
    h += "h3{font-size:15.5px;margin:18px 0 8px;}\n";
    h += "h4{font-size:14px;margin:12px 0 6px;color:#334155;}\n";
    h += "p{margin:6px 0;}\n";
    h += "section{page-break-inside:avoid;break-inside:avoid-page;}\n";
    h += "table{border-collapse:collapse;width:100%;margin:8px 0 12px;font-size:13px;}\n";
    h += "table.kv th{width:34%;text-align:left;background:#f1f5fb;font-weight:600;}\n";
    h += "table.kv th,table.kv td{border:1px solid var(--line);padding:6px 8px;vertical-align:top;word-break:break-word;}\n";
    h += "table.data th,table.data td{border:1px solid var(--line);padding:5px 7px;vertical-align:top;}\n";
    h += "table.data thead th{background:#eef3fb;font-weight:600;}\n";
    h += "table.data tbody th{background:#f8fafc;text-align:left;font-weight:600;}\n";
    h += "table.small{font-size:12px;}\n";
    h += ".num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;}\n";
    h += ".mono,code,pre{font-family:Consolas,\"Courier New\",monospace;font-size:12px;}\n";
    h += "code{background:#f1f5f9;padding:1px 4px;border-radius:3px;word-break:break-all;}\n";
    h += "pre.code{background:#f8fafc;border:1px solid var(--line);padding:10px;overflow:auto;white-space:pre-wrap;word-break:break-word;}\n";
    h += ".cards{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0 15px;}\n";
    h += ".card{flex:1 1 150px;border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:#fbfdff;}\n";
    h += ".card-num{font-size:24px;font-weight:700;color:#14418a;line-height:1.2;}\n";
    h += ".card-label{color:var(--muted);font-size:12.5px;}\n";
    h += ".hint{background:#f8fafc;border:1px solid var(--line);border-radius:6px;padding:8px 10px;color:#475569;font-size:12.5px;}\n";
    h += ".desc{color:var(--muted);font-size:12.5px;}\n";
    h += ".not-executed{background:#fff8eb;border:1px dashed #e0b25b;border-radius:6px;padding:8px 10px;color:#7a4a00;}\n";
    h += ".big-num{font-size:15px;}\n";
    h += ".chart-title{font-size:12.5px;color:#334155;margin:6px 0 2px;font-weight:600;}\n";
    h += "svg.chart{display:block;max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px;background:#fff;margin:4px 0 12px;}\n";
    h += ".svg-label{font-size:12px;fill:#1f2937;}\n";
    h += ".svg-value{font-size:12px;fill:#334155;}\n";
    h += ".svg-note{font-size:11px;fill:#64748b;}\n";
    h += "footer{margin-top:26px;padding-top:10px;border-top:1px solid var(--line);color:var(--muted);font-size:12px;}\n";
    h += "@page{size:A4;margin:14mm 12mm;}\n";
    h += "@media print{html,body{background:#fff;} .page{max-width:none;margin:0;padding:0;box-shadow:none;}"
         "table,svg.chart,.cards{page-break-inside:avoid;break-inside:avoid;} thead{display:table-header-group;} tr{page-break-inside:avoid;break-inside:avoid;}"
         ".no-print{display:none;} }\n";
    h += "</style>\n</head>\n<body>\n<div class=\"page\">\n";
    h += "<header>\n<h1>StatFlow 问卷分析报告</h1>\n";
    h += "<p class=\"subtitle\">离线单文件报告（内联 CSS 与 SVG，无外部资源，可离线打开与打印） · 与同目录分析结果 JSON 对应</p>\n";
    h += "</header>\n";
    h += render_meta(root, export_request_id, export_time, export_ms_token);
    h += render_flow(results);
    h += render_screening(results);
    h += render_variables(results);
    h += render_frequencies(results);
    h += render_descriptive(results);
    h += render_alpha(results);
    h += render_crosstabs(results);
    h += render_chi(results);
    h += render_warnings(root);
    h += render_processing(root, results, export_ms_token, export_time);
    h += "<footer>\n";
    h += "本报告由 StatFlowCli export 生成 · schema " + esc(gstr(root, "schema_version")) + " · 分析请求 " +
         esc(gstr(root, "request_id")) + " · 导出请求 " + esc(export_request_id) + "。<br>\n";
    h += "报告只包含实际执行过的分析模块；未执行模块在对应位置明确标注“未执行”。默认隐藏个人标识与开放回答原文；"
         "所有题目、选项与文本按普通文本转义呈现。\n";
    h += "</footer>\n</div>\n</body>\n</html>\n";
    return h;
}

} // namespace

int cmd_export(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    const std::string analysis_path = get("analysis");
    const std::string format = get("format");
    const std::string out = get("out");
    const std::string result_json_opt = get("result-json");
    if (analysis_path.empty() || out.empty()) {
        std::fprintf(stderr, "error: E_ARG: export requires --analysis <analysis.json> --format html --out <report.html>\n");
        return 2;
    }
    if (format != "html") {
        std::fprintf(stderr, "error: E_ARG: --format must be html (got: %s)\n", format.c_str());
        return 2;
    }
    bool rid_ok = false;
    std::string rid_err;
    const std::string request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }
    const std::string result_path = result_json_opt.empty() ? (out + ".json") : result_json_opt;
    auto t_start = std::chrono::steady_clock::now();
    auto elapsed_ms = [&]() -> double {
        return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_start).count();
    };
    EventLog ev("export", request_id);
    ev.emit("started", "init", "export started");

    auto make_request = [&]() {
        Json r = Json::object();
        r.set("analysis", Json::string(analysis_path));
        r.set("format", Json::string("html"));
        r.set("out", Json::string(out));
        return r;
    };
    auto emit_fail = [&](const std::string& code, const std::string& message, const Json& details,
                         const Json& input_json) -> int {
        int ec = exit_code_for_error(code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("export"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string("failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("export"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", make_request());
        res.set("input", input_json);
        res.set("report", Json::null());
        res.set("warnings", Json::array());
        res.set("error", make_error_json(code, message, details, error_hint(code)));
        std::string werr;
        write_json_result(result_path, res, werr);
        std::fprintf(stderr, "error: %s: %s\n", code.c_str(), message.c_str());
        ev.emit("failed", "export", message, std::nullopt, std::nullopt, std::nullopt, std::nullopt,
                std::string("failed"), ec, code, false, std::nullopt);
        return ec;
    };

    std::string raw;
    if (!is_regular_file(analysis_path) || !read_file_bytes(analysis_path, raw)) {
        Json d = Json::object();
        d.set("path", Json::string(analysis_path));
        return emit_fail("E_IO_READ", "分析结果文件不存在或不可读: " + analysis_path, d, Json::null());
    }
    const std::string analysis_sha = sha256_hex(raw);
    Json input_json = Json::object();
    input_json.set("analysis_sha256", Json::string(analysis_sha));
    input_json.set("analysis_size_bytes", Json::integer(static_cast<long long>(raw.size())));

    Json root;
    std::string jerr;
    if (!Json::parse(raw, root, jerr) || !root.is_object()) {
        Json d = Json::object();
        d.set("reason", Json::string("invalid JSON: " + jerr));
        return emit_fail("E_INVALID_ANALYSIS", "分析结果文件不是合法 JSON 对象", d, input_json);
    }
    const Json* res_p = fld(root, "results");
    std::string op = gstr(root, "operation");
    std::string st = gstr(root, "status");
    bool okflag = (fld(root, "ok") && fld(root, "ok")->is_bool()) ? fld(root, "ok")->bval : false;
    if (op != "analyze" || !res_p || !res_p->is_object() || st != "ok" || !okflag) {
        Json d = Json::object();
        d.set("operation", Json::string(op));
        d.set("status", Json::string(st));
        d.set("ok", Json::boolean(okflag));
        d.set("has_results", Json::boolean(res_p && res_p->is_object()));
        return emit_fail("E_INVALID_ANALYSIS", "只能导出成功的 analyze 结果（operation=analyze, status=ok, results 非空）", d, input_json);
    }
    std::string token = "__STATFLOW_EXPORT_MS__";
    std::string export_time = now_utc_iso();
    std::string html = build_html_impl(root, request_id, export_time, token);
    double ms_now = elapsed_ms();
    {
        char buf[64];
        std::snprintf(buf, sizeof(buf), "%.2f", ms_now);
        size_t pos = 0;
        while ((pos = html.find(token, pos)) != std::string::npos) {
            html.replace(pos, token.size(), buf);
            pos += std::string(buf).size() + 1;
        }
    }
    if (!write_file_text(out, html)) {
        Json d = Json::object();
        d.set("path", Json::string(out));
        return emit_fail("E_IO_WRITE", "报告写入失败: " + out, d, input_json);
    }
    const std::string html_sha = sha256_hex(html);
    const long long html_size = static_cast<long long>(html.size());
    double total_ms = elapsed_ms();

    Json summary = Json::object();
    summary.set("analysis_request_id", Json::string(gstr(root, "request_id")));
    summary.set("analysis_generated_at_utc", Json::string(gstr(root, "generated_at_utc")));
    summary.set("analysis_status", Json::string(st));
    if (const Json* eng = fld(root, "engine")) {
        Json e = Json::object();
        e.set("engine_id", Json::string(gstr(*eng, "engine_id")));
        e.set("config_id", Json::string(gstr(*eng, "config_id")));
        e.set("mode", Json::string(gstr(*eng, "mode")));
        summary.set("engine", e);
    }
    if (const Json* dict = fld(root, "dictionary")) {
        Json d = Json::object();
        d.set("dictionary_version", Json::string(gstr(*dict, "dictionary_version")));
        d.set("sha256", Json::string(gstr(*dict, "sha256")));
        summary.set("dictionary", d);
    }
    if (const Json* flow = fld(*res_p, "sample_flow")) {
        Json f = Json::object();
        for (const char* k : {"total", "active", "excluded", "pending_review"}) {
            const Json* p = fld(*flow, k);
            if (p) f.set(k, *p);
        }
        summary.set("sample_flow", f);
    }
    Json modules = Json::object();
    {
        const Json* fr = fld(*res_p, "frequencies");
        const Json* de = fld(*res_p, "descriptive");
        const Json* al = fld(*res_p, "reliability_alpha");
        const Json* ct = fld(*res_p, "crosstabs");
        const Json* ch = fld(*res_p, "chi_square");
        modules.set("frequencies_questions", Json::integer(fr && fr->is_object() ? (long long)fr->obj.size() : 0));
        modules.set("descriptive_variables", Json::integer(de && de->is_array() ? (long long)de->arr.size() : 0));
        modules.set("reliability_alpha_executed", Json::boolean(al && al->is_object()));
        modules.set("crosstabs", Json::integer(ct && ct->is_array() ? (long long)ct->arr.size() : 0));
        modules.set("chi_square", Json::integer(ch && ch->is_array() ? (long long)ch->arr.size() : 0));
    }
    summary.set("modules", modules);
    const Json* warns = fld(root, "warnings");
    summary.set("analysis_warning_count", Json::integer(warns && warns->is_array() ? (long long)warns->arr.size() : 0));
    summary.set("export_elapsed_ms", Json::number(total_ms));
    if (const Json* meta = fld(*res_p, "analysis_meta")) {
        const Json* p = fld(*meta, "analysis_elapsed_ms");
        summary.set("analysis_elapsed_ms", p ? *p : Json::null());
    } else {
        summary.set("analysis_elapsed_ms", Json::null());
    }

    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("export"));
    res.set("request_id", Json::string(request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("export"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    res.set("request", make_request());
    res.set("input", input_json);
    Json rep = Json::object();
    rep.set("path", Json::string(out));
    rep.set("sha256", Json::string(html_sha));
    rep.set("size_bytes", Json::integer(html_size));
    rep.set("offline", Json::boolean(true));
    rep.set("print_css", Json::boolean(true));
    rep.set("single_file", Json::boolean(true));
    res.set("report", rep);
    res.set("summary", summary);
    res.set("warnings", Json::array());
    res.set("error", Json::null());

    std::string werr;
    if (!write_json_result(result_path, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write export result envelope", std::nullopt, std::nullopt, std::nullopt,
                std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, out);
        return 3;
    }
    ev.emit("completed", "done", "export completed", std::nullopt, std::nullopt, std::nullopt, std::nullopt,
            std::string("ok"), 0, std::nullopt, true, out);
    return 0;
}

} // namespace statflow
