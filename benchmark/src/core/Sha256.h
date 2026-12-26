#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace csvbench {

// Minimal self-contained SHA-256 (FIPS 180-4). Used for file hashes and
// the protocol v1 content-boundary hash.
class Sha256 {
public:
    Sha256();
    void update(const void* data, size_t len);
    void update(const std::string& s) { update(s.data(), s.size()); }
    std::string final_hex();

private:
    void transform(const uint8_t block[64]);
    uint32_t state_[8];
    uint64_t bitlen_;
    uint8_t buffer_[64];
    size_t buffer_len_;
    bool finalized_;
};

std::string sha256_hex(const std::string& data);
// Returns lower-case hex or empty string if the file cannot be read.
std::string sha256_file_hex(const std::string& path, bool* ok = nullptr);

} // namespace csvbench
