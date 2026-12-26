#pragma once
#include "Json.h"
#include <string>

namespace csvbench {

struct EnvironmentInfo {
    Json json;
    std::string environment_id;
};

// Captures OS/CPU/memory/power/toolchain/Python library versions without personal paths.
EnvironmentInfo capture_environment(int random_seed);

} // namespace csvbench
