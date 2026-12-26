#include "Validator.h"
#include "PathUtil.h"
#include "Sha256.h"
#include <cmath>
#include <cstdint>
#include <fstream>
#include <limits>
#include <sstream>
#include <vector>

namespace csvbench {

bool read_file_bytes(const std::string& path, std::string& out) {
    std::ifstream in(path_from_utf8(path), std::ios::binary);
    if (!in) return false;
    in.seekg(0, std::ios::end);
    std::streamoff sz = in.tellg();
    if (sz < 0) return false;
    in.seekg(0, std::ios::beg);
    out.resize(static_cast<size_t>(sz));
    if (sz > 0) in.read(&out[0], sz);
    return in.good() || in.eof();
}

bool utf8_valid(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        int extra = 0;
        uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { extra = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { extra = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { extra = 3; cp = c & 0x07; }
        else return false;
        if (i + static_cast<size_t>(extra) >= n) return false;
        for (int k = 1; k <= extra; ++k) {
            unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3F);
        }
        if (extra == 1 && cp < 0x80) return false;
        if (extra == 2 && (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF))) return false;
        if (extra == 3 && (cp < 0x10000 || cp > 0x10FFFF)) return false;
        i += static_cast<size_t>(extra + 1);
    }
    return true;
}

ExpectedAnswer expected_from_json(const Json* std_ans) {
    ExpectedAnswer e;
    if (!std_ans || !std_ans->is_object()) return e;
    if (!std_ans->has("row_count") || !std_ans->has("column_count") || !std_ans->has("sum")) return e;
    e.present = true;
    e.answer.row_count = std_ans->get_int("row_count");
    e.answer.column_count = std_ans->get_int("column_count");
    e.answer.sum = std_ans->get_int("sum");
    const Json* mn = std_ans->find("min");
    const Json* mx = std_ans->find("max");
    const Json* mean = std_ans->find("mean");
    if (mn && mn->is_number()) e.answer.min = mn->type == Json::Type::Int ? mn->ival : static_cast<long long>(mn->dval);
    if (mx && mx->is_number()) e.answer.max = mx->type == Json::Type::Int ? mx->ival : static_cast<long long>(mx->dval);
    if (mean && mean->is_number()) e.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
    const Json* ch = std_ans->find("content_sha256");
    if (ch && ch->is_string()) e.content_sha256 = ch->sval;
    return e;
}

std::string app_dir_join(const std::string& base, const std::string& rel) {
    if (rel.empty()) return base;
    if (rel.size() > 1 && (rel[1] == ':' || rel[0] == '/' || rel[0] == '\\')) return rel;
    if (!base.empty() && (base.back() == '/' || base.back() == '\\')) return base + rel;
    return base + "/" + rel;
}

namespace {
void append_u64_le(Sha256& h, uint64_t v) {
    uint8_t b[8];
    for (int i = 0; i < 8; ++i) b[i] = static_cast<uint8_t>((v >> (8 * i)) & 0xff);
    h.update(b, 8);
}
} // namespace

// Streaming strict reference validator (UTF-8 no BOM, comma, quotes, LF, 5 columns).
// Memory cost is bounded by the current record/field, independent of file size.
FullVerifyOutcome full_verify_file(const std::string& path) {
    FullVerifyOutcome out;
    std::ifstream in(path_from_utf8(path), std::ios::binary);
    if (!in) {
        out.error = ErrorInfo::make("E_IO", "cannot open input file");
        return out;
    }
    const size_t BUFSZ = 1u << 20;
    std::vector<char> buf(BUFSZ);
    in.read(buf.data(), static_cast<std::streamsize>(BUFSZ));
    size_t got = static_cast<size_t>(in.gcount());
    if (got >= 3 && static_cast<unsigned char>(buf[0]) == 0xEF &&
        static_cast<unsigned char>(buf[1]) == 0xBB && static_cast<unsigned char>(buf[2]) == 0xBF) {
        out.error = ErrorInfo::make("E_ENCODING", "UTF-8 BOM is not allowed");
        return out;
    }
    if (got == 0) {
        out.error = ErrorInfo::make("E_MISSING_COLUMN", "missing header record");
        return out;
    }

    const std::vector<std::string> expected_header = {"id", "name", "region", "amount", "note"};
    Sha256 ch;
    long long rows = 0, sum = 0, mn = 0, mx = 0;
    bool have_extrema = false;
    size_t record_no = 0;
    bool in_quotes = false;
    bool pending_quote = false;
    bool after_quote = false;
    bool field_started = false;
    bool quoted_field = false;
    std::string cur;
    std::vector<std::string> fields;

    auto finish_field = [&]() {
        fields.push_back(cur);
        cur.clear();
        quoted_field = false;
        field_started = false;
        after_quote = false;
    };

    std::string err_code, err_msg;
    auto finish_record = [&]() -> bool {
        finish_field();
        if (record_no == 0) {
            if (fields.size() != expected_header.size()) {
                err_code = "E_MISSING_COLUMN"; err_msg = "header column count is not 5"; return false;
            }
            for (size_t i = 0; i < expected_header.size(); ++i) {
                if (fields[i] != expected_header[i]) {
                    err_code = "E_MISSING_COLUMN"; err_msg = "header does not match id,name,region,amount,note"; return false;
                }
            }
        } else {
            if (fields.size() != 5) {
                err_code = "E_COLUMN_COUNT"; err_msg = "data record does not have 5 columns"; return false;
            }
            for (const auto& f : fields) {
                if (!utf8_valid(f)) {
                    err_code = "E_ENCODING"; err_msg = "input is not valid UTF-8"; return false;
                }
            }
            long long id_val = 0, amt = 0;
            if (!parse_strict_int64(fields[0], id_val) || !parse_strict_int64(fields[3], amt)) {
                err_code = "E_BAD_INTEGER"; err_msg = "id or amount is not a strict decimal integer"; return false;
            }
            if (!have_extrema) { mn = mx = amt; have_extrema = true; }
            else { if (amt < mn) mn = amt; if (amt > mx) mx = amt; }
            rows++;
            sum += amt;
            append_u64_le(ch, 5);
            for (const auto& field : fields) {
                append_u64_le(ch, static_cast<uint64_t>(field.size()));
                ch.update(field);
            }
        }
        fields.clear();
        ++record_no;
        return true;
    };

    auto process_byte = [&](unsigned char c) -> bool {
        if (pending_quote) {
            pending_quote = false;
            if (c == '"') {
                cur.push_back('"');
                return true;
            }
            in_quotes = false;
            after_quote = true;
            // fall through to process c in the after_quote state
        }
        if (in_quotes) {
            if (c == '"') { pending_quote = true; return true; }
            cur.push_back(static_cast<char>(c));
            return true;
        }
        if (after_quote) {
            if (c == ',') { finish_field(); return true; }
            if (c == '\n') { return finish_record(); }
            if (c == '\r') {
                err_code = "E_CSV_PARSE"; err_msg = "CR/CRLF is not allowed; protocol requires LF"; return false;
            }
            err_code = "E_CSV_PARSE"; err_msg = "characters after closing quote"; return false;
        }
        if (c == '"') {
            if (!field_started && cur.empty() && !quoted_field) {
                in_quotes = true;
                quoted_field = true;
                field_started = true;
                return true;
            }
            err_code = "E_CSV_PARSE"; err_msg = "unexpected quote inside unquoted field"; return false;
        }
        if (c == ',') { finish_field(); return true; }
        if (c == '\n') { return finish_record(); }
        if (c == '\r') {
            err_code = "E_CSV_PARSE"; err_msg = "CR/CRLF is not allowed; protocol requires LF"; return false;
        }
        cur.push_back(static_cast<char>(c));
        field_started = true;
        return true;
    };

    while (true) {
        if (got < 3 && record_no == 0 && cur.empty() && fields.empty()) {
            // very small file: BOM check above only possible if >=3 bytes; nothing else needed
        }
        for (size_t i = 0; i < got; ++i) {
            if (!process_byte(static_cast<unsigned char>(buf[i]))) {
                out.error = ErrorInfo::make(err_code, err_msg);
                return out;
            }
        }
        if (in.bad()) {
            out.error = ErrorInfo::make("E_IO", "read failure");
            return out;
        }
        in.clear();
        in.read(buf.data(), static_cast<std::streamsize>(BUFSZ));
        got = static_cast<size_t>(in.gcount());
        if (got == 0) {
            if (in.bad()) {
                out.error = ErrorInfo::make("E_IO", "read failure");
                return out;
            }
            break;
        }
    }

    if (pending_quote) {
        pending_quote = false;
        in_quotes = false;
        after_quote = true;
    }
    if (in_quotes) {
        out.error = ErrorInfo::make("E_CSV_PARSE", "unterminated quoted field");
        return out;
    }
    if (field_started || !cur.empty() || quoted_field || after_quote || !fields.empty()) {
        if (!finish_record()) {
            out.error = ErrorInfo::make(err_code, err_msg);
            return out;
        }
    }
    if (record_no == 0) {
        out.error = ErrorInfo::make("E_MISSING_COLUMN", "missing header record");
        return out;
    }
    out.parsed = true;
    out.answer.row_count = rows;
    out.answer.column_count = 5;
    out.answer.sum = sum;
    if (rows > 0) {
        out.answer.min = mn;
        out.answer.max = mx;
        out.answer.mean = static_cast<double>(sum) / static_cast<double>(rows);
    }
    out.content_sha256 = ch.final_hex();
    return out;
}

} // namespace csvbench
