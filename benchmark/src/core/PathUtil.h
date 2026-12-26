#pragma once
#include <filesystem>
#include <string>

namespace csvbench {
std::wstring utf8_to_wide(const std::string& s);
std::string wide_to_utf8(const std::wstring& w);
std::filesystem::path path_from_utf8(const std::string& s);
} // namespace csvbench
