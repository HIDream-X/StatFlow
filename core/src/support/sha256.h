#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace statflow {

// Self-contained SHA-256 (FIPS 180-4). Same implementation as the CsvBench core.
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

} // namespace statflow
