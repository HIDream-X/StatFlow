#pragma once
#include <string>
#include <vector>

namespace statflow {

struct StrictField {
    std::string raw;
    bool quoted = false;
};

// Error raised while parsing one logical record (mirrors statflow_ref.py parse_next_record).
struct StrictParseError {
    std::string code;        // E_UNCLOSED_QUOTE | E_QUOTE_SYNTAX | E_BAD_LINE_ENDING
    std::string message;
    std::string reason;      // for E_UNCLOSED_QUOTE: "EOF inside quoted field"
    long long position = -1; // byte offset in text
    long long line = -1;     // 1-based line of position/field start
    std::string bad_char;    // for E_QUOTE_SYNTAX
    long long column_index = 0; // 1-based column of a quoted field (set for E_UNCLOSED_QUOTE)
};

// Strict CSV logical-record parser matching the P1 preview semantics byte for byte:
// UTF-8 text (BOM already stripped), ',', '"', '""' escapes, embedded LF/CRLF in quotes,
// CRLF or LF record terminators, lone CR -> E_BAD_LINE_ENDING, trailing comma at EOF yields an empty field.
class StrictRecordParser {
public:
    enum class Status { Ok, Eof, Error };

    explicit StrictRecordParser(const std::string& text) : text_(text) {}

    Status next(std::vector<StrictField>& fields, bool& had_newline, StrictParseError& err);

    size_t pos() const { return pos_; }
    void set_pos(size_t p) { pos_ = p; }
    const std::string& text() const { return text_; }

    static long long line_at(const std::string& text, size_t offset);

private:
    const std::string& text_;
    size_t pos_ = 0;
};

} // namespace statflow
