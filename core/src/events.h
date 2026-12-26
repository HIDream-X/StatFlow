#pragma once
#include <optional>
#include <string>
#include "support/json.h"

namespace statflow {

// Emits statflow-v1 JSON Lines events on stdout with the 18 fixed keys in fixed order.
class EventLog {
public:
    EventLog(std::string operation, std::string request_id)
        : operation_(std::move(operation)), request_id_(std::move(request_id)) {}

    void emit(const std::string& event, const std::string& stage, const std::string& message,
              const std::optional<std::string>& engine_id = std::nullopt,
              const std::optional<std::string>& config_id = std::nullopt,
              const std::optional<long long>& records_processed = std::nullopt,
              const std::optional<long long>& records_total = std::nullopt,
              const std::optional<std::string>& status = std::nullopt,
              const std::optional<int>& exit_code = std::nullopt,
              const std::optional<std::string>& error_code = std::nullopt,
              const std::optional<bool>& valid = std::nullopt,
              const std::optional<std::string>& result_file = std::nullopt,
              const std::optional<std::string>& warning_code = std::nullopt);

    long long sequence() const { return seq_; }

private:
    std::string operation_;
    std::string request_id_;
    long long seq_ = 0;
};

Json opt_str(const std::optional<std::string>& v);
Json opt_int(const std::optional<long long>& v);
Json opt_bool(const std::optional<bool>& v);

} // namespace statflow
