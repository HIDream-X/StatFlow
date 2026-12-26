#pragma once
#include <map>
#include <string>
#include <vector>
#include "records.h"
#include "support/json.h"

namespace statflow {

struct DictColumn {
    std::string column_id;
    int ordinal = 0;
    std::string name;
    std::string label;
    std::string type;  // id_text | numeric_integer | numeric_decimal | text | single_choice | multi_select | ordinal
    std::string role;
    bool preserve_leading_zeros = false;
    std::vector<std::string> options;                    // single_choice / multi_select
    std::map<std::string, std::string> option_labels;    // option -> display label
    std::vector<int> scale;                              // ordinal
    bool reverse_scored = false;
    std::string reverse_formula;
    int reverse_constant = 0;                            // K in "K - raw"
    std::string separator;                               // multi_select single char
    bool blank_is_missing = true;
    std::vector<std::string> missing_tokens;
};

struct ScreeningRule {
    std::string rule_id, name, type, column_id, op, when_missing, message;
    double value = 0.0;
    bool value_is_int = true;
    long long value_int = 0;
};

struct SkipRule {
    std::string rule_id, name;
    std::string when_column_id, when_op, when_value;
    bool when_value_is_numeric = false;
    double when_value_num = 0.0;
    std::vector<std::string> affects;
    std::string expect, state_if_missing, message;
};

struct ReliabilitySpec {
    bool present = false;
    std::string scale_id, label, sample_rule = "complete_case";
    bool complete_case_required = true;
    std::vector<std::string> item_column_ids;
    std::vector<std::string> reverse_item_column_ids;
};

struct AnalysisDefaults {
    std::string excluded_record_policy = "manual_review_required";
    double significance_alpha = 0.05;
    std::string quantile_method = "type7_linear";
    std::string variance = "sample_n_minus_1";
};

struct Dictionary {
    std::string schema_version;
    std::string dictionary_version;
    std::string record_id_column;
    size_t record_id_index = 0;
    std::vector<DictColumn> columns;
    std::vector<ScreeningRule> screening_rules;
    std::vector<SkipRule> skip_rules;
    ReliabilitySpec reliability;
    AnalysisDefaults defaults;
    bool blank_is_missing = true;
    std::vector<std::string> global_missing_tokens;
    std::string source_sha256;  // dictionary file bytes sha256 (set by caller)

    const DictColumn* find_column(const std::string& column_id) const;
    int column_index(const std::string& column_id) const;  // -1 if absent
};

// Validates top-level structure, column schema, cross references against the parsed CSV header
// and column ids (col01..). On failure fills issue with code E_DICTIONARY and details
// {"path": "columns[3].separator", "reason": "..."}.
bool parse_and_validate_dictionary(const Json& doc, const std::vector<std::string>& csv_header,
                                   Dictionary& out, ReadIssue& issue);

} // namespace statflow
