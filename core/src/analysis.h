#pragma once
#include <string>
#include <vector>
#include "dict.h"
#include "records.h"
#include "support/json.h"

namespace statflow {

struct ReviewAction {
    std::string action;     // "exclude" | "undo"
    std::string record_id;  // questionnaire id text (raw value of record_id_column)
};

struct AnalysisInput {
    std::vector<std::string> header;
    std::vector<std::vector<std::string>> rows;  // raw text fields, data records in file order
    Dictionary dict;
    std::vector<ReviewAction> review_actions;
    std::string input_sha256;
    std::string review_log_sha256 = "none";
    std::string engine_id;
    std::string config_id;
};

// Runs the full 5.7b statistics pipeline. Returns false with issue (E_ARG for invalid review log).
// results is the frozen `results` object (schema documented in docs/分析结果schema_v1.md);
// warnings is the top-level warnings array.
bool run_analysis(const AnalysisInput& in, Json& results, Json& warnings, ReadIssue& issue);

} // namespace statflow
