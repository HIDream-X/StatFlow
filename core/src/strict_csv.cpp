#include "strict_csv.h"

namespace statflow {

long long StrictRecordParser::line_at(const std::string& text, size_t offset) {
    long long line = 1;
    if (offset > text.size()) offset = text.size();
    for (size_t i = 0; i < offset; ++i) {
        if (text[i] == '\n') ++line;
    }
    return line;
}

StrictRecordParser::Status StrictRecordParser::next(std::vector<StrictField>& fields, bool& had_newline,
                                                    StrictParseError& err) {
    const std::string& t = text_;
    const size_t n = t.size();
    fields.clear();
    had_newline = false;
    if (pos_ >= n) return Status::Eof;
    size_t i = pos_;
    while (true) {
        if (i < n && t[i] == '"') {
            size_t field_start = i;
            ++i;
            std::string buf;
            while (true) {
                if (i >= n) {
                    err.code = "E_UNCLOSED_QUOTE";
                    err.message = "未闭合的引号：字段在文件结束前没有闭合";
                    err.reason = "EOF inside quoted field";
                    err.position = static_cast<long long>(field_start);
                    err.line = line_at(t, field_start);
                    err.column_index = static_cast<long long>(fields.size()) + 1;
                    return Status::Error;
                }
                char ch = t[i];
                if (ch == '"') {
                    if (i + 1 < n && t[i + 1] == '"') { buf.push_back('"'); i += 2; continue; }
                    ++i;
                    break;
                }
                buf.push_back(ch);
                ++i;
            }
            if (i < n && t[i] != ',' && t[i] != '\r' && t[i] != '\n') {
                err.code = "E_QUOTE_SYNTAX";
                err.message = "引号闭合后存在非法字符";
                err.position = static_cast<long long>(i);
                err.bad_char = std::string(1, t[i]);
                err.line = line_at(t, i);
                return Status::Error;
            }
            fields.push_back(StrictField{buf, true});
            if (i >= n) { pos_ = n; return Status::Ok; }
            char ch = t[i];
            if (ch == ',') { ++i; continue; }
            if (ch == '\r') {
                if (i + 1 < n && t[i + 1] == '\n') { pos_ = i + 2; had_newline = true; return Status::Ok; }
                err.code = "E_BAD_LINE_ENDING";
                err.message = "孤立的 CR 换行（仅支持 LF 或 CRLF）";
                err.position = static_cast<long long>(i);
                return Status::Error;
            }
            if (ch == '\n') { pos_ = i + 1; had_newline = true; return Status::Ok; }
        } else {
            size_t start = i;
            while (i < n && t[i] != ',' && t[i] != '\r' && t[i] != '\n') {
                if (t[i] == '"') {
                    err.code = "E_QUOTE_SYNTAX";
                    err.message = "非引号起始字段中出现引号";
                    err.position = static_cast<long long>(i);
                    err.bad_char = "\"";
                    err.line = line_at(t, i);
                    return Status::Error;
                }
                ++i;
            }
            fields.push_back(StrictField{t.substr(start, i - start), false});
            if (i >= n) { pos_ = n; return Status::Ok; }
            char ch = t[i];
            if (ch == ',') {
                ++i;
                if (i >= n) {
                    fields.push_back(StrictField{"", false});
                    pos_ = n;
                    return Status::Ok;
                }
                continue;
            }
            if (ch == '\r') {
                if (i + 1 < n && t[i + 1] == '\n') { pos_ = i + 2; had_newline = true; return Status::Ok; }
                err.code = "E_BAD_LINE_ENDING";
                err.message = "孤立的 CR 换行（仅支持 LF 或 CRLF）";
                err.position = static_cast<long long>(i);
                return Status::Error;
            }
            if (ch == '\n') { pos_ = i + 1; had_newline = true; return Status::Ok; }
        }
    }
}

} // namespace statflow
