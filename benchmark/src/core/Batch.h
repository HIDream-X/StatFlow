#pragma once
#include <map>
#include <string>

namespace csvbench {
int cmd_environment(const std::map<std::string, std::string>& opts);
int cmd_worker(const std::map<std::string, std::string>& opts);
int cmd_run_batch(const std::map<std::string, std::string>& opts);
int cmd_summarize(const std::map<std::string, std::string>& opts);
} // namespace csvbench
