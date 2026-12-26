#pragma once
#include <map>
#include <optional>
#include <string>
#include "records.h"
#include "engines.h"
#include "support/json.h"

namespace statflow {

using OptMap = std::map<std::string, std::string>;

int cmd_list_engines(const OptMap& opts);
int cmd_preview(const OptMap& opts);
int cmd_trial(const OptMap& opts);
int cmd_read_records(const OptMap& opts);
int cmd_analyze(const OptMap& opts);
int cmd_export(const OptMap& opts);
int cmd_recommend(const OptMap& opts);

// shared helpers (op_common.cpp)
bool write_json_result(const std::string& path, const Json& j, std::string& err);
std::string request_id_from_opts(const OptMap& opts, bool& ok, std::string& err_msg);
Json engine_json(const std::string& engine_id, const ResolvedConfig* cfg);  // declared in engines.h users
Json make_error_json(const std::string& code, const std::string& message, const Json& details,
                     const std::string& hint);
int input_fingerprint(const std::string& path, std::string& sha_out, long long& size_out, bool& ok);
// Test-only deterministic cancellation hook: if env STATFLOW_TEST_CANCEL_AFTER_RECORDS is set and
// records_processed >= threshold, sets g_cancel_flag. Returns true if the cancel flag is now set.
bool test_cancel_reached(long long records_processed);

} // namespace statflow
