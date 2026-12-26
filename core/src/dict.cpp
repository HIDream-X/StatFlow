#include "dict.h"
#include "support/util.h"
#include <cmath>
#include <cstdio>
#include <set>

namespace statflow {
namespace {

const char* kTypes[] = {"id_text", "numeric_integer", "numeric_decimal", "text",
                        "single_choice", "multi_select", "ordinal"};

bool is_valid_type(const std::string& t) {
    for (const char* x : kTypes) if (t == x) return true;
    return false;
}

bool is_numeric_type(const std::string& t) {
    return t == "numeric_integer" || t == "numeric_decimal";
}

bool dict_fail(ReadIssue& issue, const std::string& path, const std::string& reason) {
    issue.code = "E_DICTIONARY";
    issue.message = "字典校验失败: " + reason;
    issue.details = Json::object();
    issue.details.set("path", Json::string(path));
    issue.details.set("reason", Json::string(reason));
    issue.finalize();
    return false;
}

bool get_string_field(const Json& obj, const std::string& key, const std::string& path, std::string& out,
                      ReadIssue& issue, bool required = true, const std::string& def = "") {
    const Json* p = obj.find(key);
    if (!p) {
        if (required) return dict_fail(issue, path + "." + key, "missing required string field");
        out = def;
        return true;
    }
    if (!p->is_string()) return dict_fail(issue, path + "." + key, "expected string");
    out = p->sval;
    return true;
}

bool get_opt_bool(const Json& obj, const std::string& key, const std::string& path, bool def, bool& out,
                  ReadIssue& issue) {
    const Json* p = obj.find(key);
    if (!p) { out = def; return true; }
    if (!p->is_bool()) return dict_fail(issue, path + "." + key, "expected boolean");
    out = p->bval;
    return true;
}

bool get_string_array(const Json& obj, const std::string& key, const std::string& path, bool required,
                      std::vector<std::string>& out, ReadIssue& issue) {
    const Json* p = obj.find(key);
    if (!p) {
        if (required) return dict_fail(issue, path + "." + key, "missing required array field");
        out.clear();
        return true;
    }
    if (!p->is_array()) return dict_fail(issue, path + "." + key, "expected array");
    out.clear();
    for (size_t i = 0; i < p->arr.size(); ++i) {
        if (!p->arr[i].is_string()) return dict_fail(issue, path + "." + key + "[" + std::to_string(i) + "]", "expected string");
        out.push_back(p->arr[i].sval);
    }
    return true;
}

// Parse "K - raw" formula (allows optional spaces). Returns K >= 0, or -1 when invalid.
int parse_reverse_formula(const std::string& s) {
    size_t i = 0, n = s.size();
    auto skip = [&] { while (i < n && (s[i] == ' ' || s[i] == '\t')) ++i; };
    skip();
    size_t start = i;
    while (i < n && s[i] >= '0' && s[i] <= '9') ++i;
    if (i == start) return -1;
    std::string num = s.substr(start, i - start);
    long long k = 0;
    if (!parse_strict_int64(num, k) || k < 0 || k > 100000) return -1;
    skip();
    if (i >= n || s[i] != '-') return -1;
    ++i;
    skip();
    if (s.compare(i, 3, "raw") != 0) return -1;
    i += 3;
    skip();
    if (i != n) return -1;
    return static_cast<int>(k);
}

} // namespace

const DictColumn* Dictionary::find_column(const std::string& column_id) const {
    for (const auto& c : columns) if (c.column_id == column_id) return &c;
    return nullptr;
}

int Dictionary::column_index(const std::string& column_id) const {
    for (size_t i = 0; i < columns.size(); ++i) if (columns[i].column_id == column_id) return static_cast<int>(i);
    return -1;
}

bool parse_and_validate_dictionary(const Json& doc, const std::vector<std::string>& csv_header,
                                   Dictionary& out, ReadIssue& issue) {
    if (!doc.is_object()) return dict_fail(issue, "$", "dictionary root must be an object");
    out = Dictionary{};

    if (!get_string_field(doc, "schema_version", "$", out.schema_version, issue)) return false;
    if (out.schema_version != kSchemaVersion)
        return dict_fail(issue, "schema_version", "unsupported dictionary schema_version: " + out.schema_version);
    if (!get_string_field(doc, "dictionary_version", "$", out.dictionary_version, issue)) return false;
    if (out.dictionary_version.empty()) return dict_fail(issue, "dictionary_version", "must be non-empty");

    // source (required per spec, encoding must be utf-8 when present)
    const Json* src = doc.find("source");
    if (!src || !src->is_object()) return dict_fail(issue, "source", "missing required object field");
    std::string src_enc;
    if (!get_string_field(*src, "encoding", "source", src_enc, issue, false, "utf-8")) return false;
    if (src_enc != "utf-8") return dict_fail(issue, "source.encoding", "only encoding=utf-8 is supported");

    if (!get_string_field(doc, "record_id_column", "$", out.record_id_column, issue)) return false;

    // columns
    const Json* cols = doc.find("columns");
    if (!cols || !cols->is_array() || cols->arr.empty())
        return dict_fail(issue, "columns", "must be a non-empty array");
    if (cols->arr.size() != csv_header.size()) {
        return dict_fail(issue, "columns",
                         "columns count " + std::to_string(cols->arr.size()) + " != csv header count " +
                             std::to_string(csv_header.size()));
    }
    out.columns.reserve(cols->arr.size());
    for (size_t i = 0; i < cols->arr.size(); ++i) {
        const Json& cj = cols->arr[i];
        const std::string cp = "columns[" + std::to_string(i) + "]";
        if (!cj.is_object()) return dict_fail(issue, cp, "expected object");
        DictColumn c;
        if (!get_string_field(cj, "column_id", cp, c.column_id, issue)) return false;
        char expect_id[32];
        std::snprintf(expect_id, sizeof(expect_id), "col%02zu", i + 1);
        if (c.column_id != expect_id)
            return dict_fail(issue, cp + ".column_id",
                             std::string("expected ") + expect_id + " at this position, got " + c.column_id);
        const Json* ord = cj.find("ordinal");
        if (!ord || ord->type != Json::Type::Int)
            return dict_fail(issue, cp + ".ordinal", "missing integer ordinal");
        if (ord->ival != static_cast<long long>(i + 1))
            return dict_fail(issue, cp + ".ordinal", "ordinal does not match column position");
        c.ordinal = static_cast<int>(ord->ival);
        if (!get_string_field(cj, "name", cp, c.name, issue)) return false;
        if (c.name != csv_header[i])
            return dict_fail(issue, cp + ".name", "name \"" + c.name + "\" does not match CSV header \"" + csv_header[i] + "\"");
        if (!get_string_field(cj, "label", cp, c.label, issue)) return false;
        if (!get_string_field(cj, "type", cp, c.type, issue)) return false;
        if (!is_valid_type(c.type)) return dict_fail(issue, cp + ".type", "unknown column type: " + c.type);
        if (!get_string_array(cj, "missing_tokens", cp, true, c.missing_tokens, issue)) return false;
        if (!get_string_field(cj, "role", cp, c.role, issue, false, "")) return false;
        if (!get_opt_bool(cj, "preserve_leading_zeros", cp, false, c.preserve_leading_zeros, issue)) return false;

        if (c.type == "single_choice" || c.type == "multi_select") {
            if (!get_string_array(cj, "options", cp, true, c.options, issue)) return false;
            if (c.options.empty()) return dict_fail(issue, cp + ".options", "options must be non-empty");
            std::set<std::string> seen;
            for (size_t k = 0; k < c.options.size(); ++k) {
                if (c.options[k].empty())
                    return dict_fail(issue, cp + ".options[" + std::to_string(k) + "]", "option must be non-empty");
                if (!seen.insert(c.options[k]).second)
                    return dict_fail(issue, cp + ".options[" + std::to_string(k) + "]", "duplicate option: " + c.options[k]);
            }
            const Json* ol = cj.find("option_labels");
            if (ol) {
                if (!ol->is_object()) return dict_fail(issue, cp + ".option_labels", "expected object");
                for (const auto& kv : ol->obj) {
                    if (!seen.count(kv.first))
                        return dict_fail(issue, cp + ".option_labels." + kv.first, "label references unknown option");
                    if (!kv.second.is_string())
                        return dict_fail(issue, cp + ".option_labels." + kv.first, "expected string");
                    c.option_labels[kv.first] = kv.second.sval;
                }
            }
        }
        if (c.type == "multi_select") {
            if (!get_string_field(cj, "separator", cp, c.separator, issue)) return false;
            // single character (one UTF-8 code point)
            size_t bytes = c.separator.size();
            if (bytes == 0) return dict_fail(issue, cp + ".separator", "separator must be a single character");
            if (bytes > 1) {
                unsigned char b0 = static_cast<unsigned char>(c.separator[0]);
                size_t need = (b0 < 0x80) ? 1 : (b0 >= 0xF0 ? 4 : (b0 >= 0xE0 ? 3 : 2));
                if (bytes != need) return dict_fail(issue, cp + ".separator", "separator must be a single character");
            }
            if (!get_opt_bool(cj, "blank_is_missing", cp, true, c.blank_is_missing, issue)) return false;
        }
        if (c.type == "ordinal") {
            const Json* sc = cj.find("scale");
            if (!sc || !sc->is_array() || sc->arr.empty())
                return dict_fail(issue, cp + ".scale", "scale must be a non-empty integer array");
            std::set<int> seen;
            for (size_t k = 0; k < sc->arr.size(); ++k) {
                const Json& v = sc->arr[k];
                long long iv = 0;
                bool okint = false;
                if (v.type == Json::Type::Int) { iv = v.ival; okint = true; }
                else if (v.type == Json::Type::Double && v.dval == std::floor(v.dval) &&
                         std::fabs(v.dval) < 1e9) { iv = static_cast<long long>(v.dval); okint = true; }
                if (!okint) return dict_fail(issue, cp + ".scale[" + std::to_string(k) + "]", "scale values must be integers");
                if (!seen.insert(static_cast<int>(iv)).second)
                    return dict_fail(issue, cp + ".scale[" + std::to_string(k) + "]", "duplicate scale value");
                c.scale.push_back(static_cast<int>(iv));
            }
            if (!get_opt_bool(cj, "reverse_scored", cp, false, c.reverse_scored, issue)) return false;
            if (c.reverse_scored) {
                if (!get_string_field(cj, "reverse_formula", cp, c.reverse_formula, issue)) return false;
                int kconst = parse_reverse_formula(c.reverse_formula);
                if (kconst < 0)
                    return dict_fail(issue, cp + ".reverse_formula", "unsupported formula (expected \"K - raw\"): " + c.reverse_formula);
                int mn = c.scale[0], mx = c.scale[0];
                for (int s : c.scale) { if (s < mn) mn = s; if (s > mx) mx = s; }
                if (kconst != mn + mx)
                    return dict_fail(issue, cp + ".reverse_formula",
                                     "reverse constant does not equal scale min+max (" + std::to_string(mn + mx) + ")");
                c.reverse_constant = kconst;
            }
        }
        out.columns.push_back(std::move(c));
    }

    // record_id_column
    int ridx = out.column_index(out.record_id_column);
    if (ridx < 0) return dict_fail(issue, "record_id_column", "unknown column_id: " + out.record_id_column);
    if (out.columns[static_cast<size_t>(ridx)].type != "id_text")
        return dict_fail(issue, "record_id_column", "record_id_column must reference an id_text column");
    out.record_id_index = static_cast<size_t>(ridx);

    // missing
    const Json* miss = doc.find("missing");
    if (!miss || !miss->is_object()) return dict_fail(issue, "missing", "missing required object field");
    if (!get_opt_bool(*miss, "blank_is_missing", "missing", true, out.blank_is_missing, issue)) return false;
    if (!get_string_array(*miss, "tokens", "missing", true, out.global_missing_tokens, issue)) return false;

    // skip_rules
    const Json* skips = doc.find("skip_rules");
    if (!skips || !skips->is_array()) return dict_fail(issue, "skip_rules", "missing required array field");
    std::set<std::string> rule_ids;
    for (size_t i = 0; i < skips->arr.size(); ++i) {
        const Json& rj = skips->arr[i];
        const std::string rp = "skip_rules[" + std::to_string(i) + "]";
        if (!rj.is_object()) return dict_fail(issue, rp, "expected object");
        SkipRule r;
        if (!get_string_field(rj, "rule_id", rp, r.rule_id, issue)) return false;
        if (r.rule_id.empty()) return dict_fail(issue, rp + ".rule_id", "must be non-empty");
        if (!rule_ids.insert(r.rule_id).second) return dict_fail(issue, rp + ".rule_id", "duplicate rule_id: " + r.rule_id);
        if (!get_string_field(rj, "name", rp, r.name, issue, false, "")) return false;
        const Json* w = rj.find("when");
        if (!w || !w->is_object()) return dict_fail(issue, rp + ".when", "missing required object field");
        if (!get_string_field(*w, "column_id", rp + ".when", r.when_column_id, issue)) return false;
        int widx = out.column_index(r.when_column_id);
        if (widx < 0) return dict_fail(issue, rp + ".when.column_id", "unknown column_id: " + r.when_column_id);
        if (!get_string_field(*w, "op", rp + ".when", r.when_op, issue)) return false;
        if (r.when_op != "eq" && r.when_op != "ne" && r.when_op != "lt" && r.when_op != "le" &&
            r.when_op != "gt" && r.when_op != "ge")
            return dict_fail(issue, rp + ".when.op", "unsupported op: " + r.when_op);
        if (r.when_op != "eq" && r.when_op != "ne" && !is_numeric_type(out.columns[static_cast<size_t>(widx)].type))
            return dict_fail(issue, rp + ".when.op", "ordered comparison requires a numeric when column");
        const Json* v = w->find("value");
        if (!v) return dict_fail(issue, rp + ".when.value", "missing required value");
        if (v->is_string()) {
            r.when_value = v->sval;
            double d = 0.0;
            if (parse_strict_double_text(v->sval, d)) { r.when_value_is_numeric = true; r.when_value_num = d; }
        } else if (v->type == Json::Type::Int) {
            r.when_value = std::to_string(v->ival);
            r.when_value_is_numeric = true;
            r.when_value_num = static_cast<double>(v->ival);
        } else if (v->type == Json::Type::Double) {
            char buf[64];
            std::snprintf(buf, sizeof(buf), "%.15g", v->dval);
            r.when_value = buf;
            r.when_value_is_numeric = true;
            r.when_value_num = v->dval;
        } else {
            return dict_fail(issue, rp + ".when.value", "expected string or number");
        }
        if (!get_string_array(rj, "affects", rp, true, r.affects, issue)) return false;
        if (r.affects.empty()) return dict_fail(issue, rp + ".affects", "must be non-empty");
        for (size_t k = 0; k < r.affects.size(); ++k) {
            if (out.column_index(r.affects[k]) < 0)
                return dict_fail(issue, rp + ".affects[" + std::to_string(k) + "]", "unknown column_id: " + r.affects[k]);
        }
        if (!get_string_field(rj, "state_if_missing", rp, r.state_if_missing, issue)) return false;
        if (r.state_if_missing != "skipped")
            return dict_fail(issue, rp + ".state_if_missing", "only state_if_missing=skipped is supported");
        if (!get_string_field(rj, "expect", rp, r.expect, issue, false, "missing")) return false;
        if (r.expect != "missing") return dict_fail(issue, rp + ".expect", "only expect=missing is supported");
        if (!get_string_field(rj, "message", rp, r.message, issue, false, "")) return false;
        out.skip_rules.push_back(std::move(r));
    }

    // screening_rules
    const Json* scr = doc.find("screening_rules");
    if (!scr || !scr->is_array()) return dict_fail(issue, "screening_rules", "missing required array field");
    rule_ids.clear();
    for (size_t i = 0; i < scr->arr.size(); ++i) {
        const Json& rj = scr->arr[i];
        const std::string rp = "screening_rules[" + std::to_string(i) + "]";
        if (!rj.is_object()) return dict_fail(issue, rp, "expected object");
        ScreeningRule r;
        if (!get_string_field(rj, "rule_id", rp, r.rule_id, issue)) return false;
        if (r.rule_id.empty()) return dict_fail(issue, rp + ".rule_id", "must be non-empty");
        if (!rule_ids.insert(r.rule_id).second) return dict_fail(issue, rp + ".rule_id", "duplicate rule_id: " + r.rule_id);
        if (!get_string_field(rj, "name", rp, r.name, issue, false, "")) return false;
        if (!get_string_field(rj, "type", rp, r.type, issue)) return false;
        if (r.type != "threshold") return dict_fail(issue, rp + ".type", "only threshold rules are supported");
        if (!get_string_field(rj, "column_id", rp, r.column_id, issue)) return false;
        int cidx = out.column_index(r.column_id);
        if (cidx < 0) return dict_fail(issue, rp + ".column_id", "unknown column_id: " + r.column_id);
        if (!is_numeric_type(out.columns[static_cast<size_t>(cidx)].type))
            return dict_fail(issue, rp + ".column_id", "threshold rule requires a numeric column");
        if (!get_string_field(rj, "op", rp, r.op, issue)) return false;
        if (r.op != "lt" && r.op != "le" && r.op != "gt" && r.op != "ge" && r.op != "eq" && r.op != "ne")
            return dict_fail(issue, rp + ".op", "unsupported op: " + r.op);
        const Json* v = rj.find("value");
        if (!v || !(v->type == Json::Type::Int || v->type == Json::Type::Double))
            return dict_fail(issue, rp + ".value", "threshold value must be a number");
        if (v->type == Json::Type::Int) { r.value_is_int = true; r.value_int = v->ival; r.value = static_cast<double>(v->ival); }
        else { r.value_is_int = false; r.value = v->dval; }
        if (!get_string_field(rj, "when_missing", rp, r.when_missing, issue, false, "not_applicable")) return false;
        if (r.when_missing != "not_applicable")
            return dict_fail(issue, rp + ".when_missing", "only when_missing=not_applicable is supported");
        if (!get_string_field(rj, "message", rp, r.message, issue, false, "")) return false;
        out.screening_rules.push_back(std::move(r));
    }

    // analysis_defaults
    const Json* ad = doc.find("analysis_defaults");
    if (!ad || !ad->is_object()) return dict_fail(issue, "analysis_defaults", "missing required object field");
    if (ad->has("significance_alpha")) {
        const Json* a = ad->find("significance_alpha");
        if (!(a->type == Json::Type::Double || a->type == Json::Type::Int))
            return dict_fail(issue, "analysis_defaults.significance_alpha", "expected number");
        double av = a->type == Json::Type::Int ? static_cast<double>(a->ival) : a->dval;
        if (!(av > 0.0 && av < 1.0))
            return dict_fail(issue, "analysis_defaults.significance_alpha", "alpha must be in (0,1)");
        out.defaults.significance_alpha = av;
    }
    if (ad->has("quantile_method")) {
        if (!get_string_field(*ad, "quantile_method", "analysis_defaults", out.defaults.quantile_method, issue)) return false;
        if (out.defaults.quantile_method != "type7_linear")
            return dict_fail(issue, "analysis_defaults.quantile_method", "only type7_linear is supported");
    }
    if (ad->has("variance")) {
        if (!get_string_field(*ad, "variance", "analysis_defaults", out.defaults.variance, issue)) return false;
        if (out.defaults.variance != "sample_n_minus_1")
            return dict_fail(issue, "analysis_defaults.variance", "only sample_n_minus_1 is supported");
    }
    if (ad->has("excluded_record_policy")) {
        if (!get_string_field(*ad, "excluded_record_policy", "analysis_defaults", out.defaults.excluded_record_policy, issue)) return false;
        if (out.defaults.excluded_record_policy != "manual_review_required")
            return dict_fail(issue, "analysis_defaults.excluded_record_policy", "only manual_review_required is supported");
    }

    // reliability (optional)
    const Json* rel = doc.find("reliability");
    if (rel) {
        if (!rel->is_object()) return dict_fail(issue, "reliability", "expected object");
        ReliabilitySpec rs;
        rs.present = true;
        if (!get_string_field(*rel, "scale_id", "reliability", rs.scale_id, issue)) return false;
        if (!get_string_field(*rel, "label", "reliability", rs.label, issue, false, "")) return false;
        if (!get_string_array(*rel, "item_column_ids", "reliability", true, rs.item_column_ids, issue)) return false;
        if (rs.item_column_ids.empty()) return dict_fail(issue, "reliability.item_column_ids", "must be non-empty");
        std::set<std::string> items;
        for (size_t i = 0; i < rs.item_column_ids.size(); ++i) {
            const std::string& id = rs.item_column_ids[i];
            int idx = out.column_index(id);
            if (idx < 0) return dict_fail(issue, "reliability.item_column_ids[" + std::to_string(i) + "]", "unknown column_id: " + id);
            if (out.columns[static_cast<size_t>(idx)].type != "ordinal")
                return dict_fail(issue, "reliability.item_column_ids[" + std::to_string(i) + "]", "item column must be ordinal: " + id);
            if (!items.insert(id).second)
                return dict_fail(issue, "reliability.item_column_ids[" + std::to_string(i) + "]", "duplicate item: " + id);
        }
        if (!get_string_array(*rel, "reverse_item_column_ids", "reliability", false, rs.reverse_item_column_ids, issue)) return false;
        for (size_t i = 0; i < rs.reverse_item_column_ids.size(); ++i) {
            const std::string& id = rs.reverse_item_column_ids[i];
            if (!items.count(id))
                return dict_fail(issue, "reliability.reverse_item_column_ids[" + std::to_string(i) + "]",
                                 "reverse item is not in item_column_ids: " + id);
            const DictColumn* c = out.find_column(id);
            if (!c->reverse_scored || c->reverse_formula.empty())
                return dict_fail(issue, "reliability.reverse_item_column_ids[" + std::to_string(i) + "]",
                                 "column is not declared reverse_scored with formula: " + id);
        }
        if (!get_string_field(*rel, "sample_rule", "reliability", rs.sample_rule, issue, false, "complete_case")) return false;
        if (rs.sample_rule != "complete_case")
            return dict_fail(issue, "reliability.sample_rule", "only complete_case is supported");
        if (!get_opt_bool(*rel, "complete_case_required", "reliability", true, rs.complete_case_required, issue)) return false;
        if (!rs.complete_case_required)
            return dict_fail(issue, "reliability.complete_case_required", "only complete_case_required=true is supported");
        out.reliability = rs;
    }

    return true;
}

} // namespace statflow
