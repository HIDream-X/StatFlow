#include "events.h"
#include "support/util.h"
#include <cstdio>

namespace statflow {

Json opt_str(const std::optional<std::string>& v) { return v ? Json::string(*v) : Json::null(); }
Json opt_int(const std::optional<long long>& v) { return v ? Json::integer(*v) : Json::null(); }
Json opt_bool(const std::optional<bool>& v) { return v ? Json::boolean(*v) : Json::null(); }

void EventLog::emit(const std::string& event, const std::string& stage, const std::string& message,
                    const std::optional<std::string>& engine_id,
                    const std::optional<std::string>& config_id,
                    const std::optional<long long>& records_processed,
                    const std::optional<long long>& records_total,
                    const std::optional<std::string>& status,
                    const std::optional<int>& exit_code,
                    const std::optional<std::string>& error_code,
                    const std::optional<bool>& valid,
                    const std::optional<std::string>& result_file,
                    const std::optional<std::string>& warning_code) {
    ++seq_;
    Json j = Json::object();
    j.set("schema_version", Json::string(kSchemaVersion));
    j.set("operation", Json::string(operation_));
    j.set("request_id", Json::string(request_id_));
    j.set("sequence", Json::integer(seq_));
    j.set("timestamp_utc", Json::string(now_utc_iso()));
    j.set("event", Json::string(event));
    j.set("stage", opt_str(stage));
    j.set("message", opt_str(message));
    j.set("engine_id", opt_str(engine_id));
    j.set("config_id", opt_str(config_id));
    j.set("records_processed", opt_int(records_processed));
    j.set("records_total", opt_int(records_total));
    j.set("status", opt_str(status));
    j.set("exit_code", exit_code ? Json::integer(*exit_code) : Json::null());
    j.set("error_code", opt_str(error_code));
    j.set("valid", opt_bool(valid));
    j.set("result_file", opt_str(result_file));
    j.set("warning_code", opt_str(warning_code));
    std::string line = j.dump(false) + "\n";
    std::fwrite(line.data(), 1, line.size(), stdout);
    std::fflush(stdout);
}

} // namespace statflow
