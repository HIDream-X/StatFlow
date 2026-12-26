#include "json.h"
#include <cerrno>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <sstream>

namespace statflow {
namespace {
void escape_string(const std::string& s, std::string& out) {
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
}

void dump_value(const Json& j, bool pretty, int indent, std::string& out) {
    switch (j.type) {
        case Json::Type::Null: out += "null"; break;
        case Json::Type::Bool: out += j.bval ? "true" : "false"; break;
        case Json::Type::Int: out += std::to_string(j.ival); break;
        case Json::Type::Double: {
            if (!std::isfinite(j.dval)) { out += "null"; break; }
            // Shortest round-trip representation (same style as Python repr floats).
            char buf[64];
            auto res = std::to_chars(buf, buf + sizeof(buf), j.dval);
            std::string s;
            if (res.ec == std::errc()) {
                s.assign(buf, res.ptr);
                if (s.find('.') == std::string::npos && s.find('e') == std::string::npos &&
                    s.find('E') == std::string::npos) {
                    s += ".0";
                }
            } else {
                std::snprintf(buf, sizeof(buf), "%.15g", j.dval);
                s = buf;
            }
            out += s;
            break;
        }
        case Json::Type::String: escape_string(j.sval, out); break;
        case Json::Type::Array: {
            out.push_back('[');
            for (size_t i = 0; i < j.arr.size(); ++i) {
                if (i) out.push_back(',');
                if (pretty) { out.push_back('\n'); out.append((indent + 2) * 2, ' '); }
                dump_value(j.arr[i], pretty, indent + 2, out);
            }
            if (pretty && !j.arr.empty()) { out.push_back('\n'); out.append(indent * 2, ' '); }
            out.push_back(']');
            break;
        }
        case Json::Type::Object: {
            out.push_back('{');
            for (size_t i = 0; i < j.obj.size(); ++i) {
                if (i) out.push_back(',');
                if (pretty) { out.push_back('\n'); out.append((indent + 2) * 2, ' '); }
                escape_string(j.obj[i].first, out);
                out.push_back(':');
                if (pretty) out.push_back(' ');
                dump_value(j.obj[i].second, pretty, indent + 2, out);
            }
            if (pretty && !j.obj.empty()) { out.push_back('\n'); out.append(indent * 2, ' '); }
            out.push_back('}');
            break;
        }
    }
}

class Parser {
public:
    explicit Parser(const std::string& s) : s_(s) {}
    bool parse(Json& out, std::string& err) {
        skip_ws();
        if (!value(out, err)) return false;
        skip_ws();
        if (pos_ != s_.size()) { err = "trailing characters after JSON value"; return false; }
        return true;
    }
private:
    const std::string& s_;
    size_t pos_ = 0;
    void skip_ws() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\n' || s_[pos_] == '\r')) ++pos_; }
    bool literal(const char* lit) {
        size_t n = 0; while (lit[n]) ++n;
        if (s_.compare(pos_, n, lit) == 0) { pos_ += n; return true; }
        return false;
    }
    bool value(Json& out, std::string& err) {
        skip_ws();
        if (pos_ >= s_.size()) { err = "unexpected end of JSON"; return false; }
        char c = s_[pos_];
        if (c == '{') return object(out, err);
        if (c == '[') return array(out, err);
        if (c == '"') { std::string str; if (!string(str, err)) return false; out = Json::string(str); return true; }
        if (literal("null")) { out = Json::null(); return true; }
        if (literal("true")) { out = Json::boolean(true); return true; }
        if (literal("false")) { out = Json::boolean(false); return true; }
        if (c == '-' || (c >= '0' && c <= '9')) return number(out, err);
        err = "invalid JSON value"; return false;
    }
    bool object(Json& out, std::string& err) {
        out = Json::object(); ++pos_;
        skip_ws();
        if (pos_ < s_.size() && s_[pos_] == '}') { ++pos_; return true; }
        while (true) {
            skip_ws();
            if (pos_ >= s_.size() || s_[pos_] != '"') { err = "expected object key"; return false; }
            std::string key;
            if (!string(key, err)) return false;
            skip_ws();
            if (pos_ >= s_.size() || s_[pos_] != ':') { err = "expected ':'"; return false; }
            ++pos_;
            Json v;
            if (!value(v, err)) return false;
            out.set(key, v);
            skip_ws();
            if (pos_ >= s_.size()) { err = "unterminated object"; return false; }
            if (s_[pos_] == ',') { ++pos_; continue; }
            if (s_[pos_] == '}') { ++pos_; return true; }
            err = "expected ',' or '}'"; return false;
        }
    }
    bool array(Json& out, std::string& err) {
        out = Json::array(); ++pos_;
        skip_ws();
        if (pos_ < s_.size() && s_[pos_] == ']') { ++pos_; return true; }
        while (true) {
            Json v;
            if (!value(v, err)) return false;
            out.push(v);
            skip_ws();
            if (pos_ >= s_.size()) { err = "unterminated array"; return false; }
            if (s_[pos_] == ',') { ++pos_; continue; }
            if (s_[pos_] == ']') { ++pos_; return true; }
            err = "expected ',' or ']'"; return false;
        }
    }
    bool string(std::string& out, std::string& err) {
        ++pos_; out.clear();
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c == '\\') {
                if (pos_ >= s_.size()) { err = "unterminated escape"; return false; }
                char e = s_[pos_++];
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        if (pos_ + 4 > s_.size()) { err = "short \\u escape"; return false; }
                        unsigned cp = 0;
                        for (int i = 0; i < 4; ++i) {
                            char h = s_[pos_++]; cp <<= 4;
                            if (h >= '0' && h <= '9') cp |= unsigned(h - '0');
                            else if (h >= 'a' && h <= 'f') cp |= unsigned(h - 'a' + 10);
                            else if (h >= 'A' && h <= 'F') cp |= unsigned(h - 'A' + 10);
                            else { err = "bad \\u hex"; return false; }
                        }
                        if (cp < 0x80) out.push_back(char(cp));
                        else if (cp < 0x800) {
                            out.push_back(char(0xC0 | (cp >> 6)));
                            out.push_back(char(0x80 | (cp & 0x3F)));
                        } else if (cp >= 0xD800 && cp <= 0xDBFF && pos_ + 6 <= s_.size() &&
                                   s_[pos_] == '\\' && s_[pos_ + 1] == 'u') {
                            unsigned lo = 0;
                            size_t save = pos_;
                            pos_ += 2;
                            bool ok = true;
                            for (int i = 0; i < 4; ++i) {
                                char h = s_[pos_++]; lo <<= 4;
                                if (h >= '0' && h <= '9') lo |= unsigned(h - '0');
                                else if (h >= 'a' && h <= 'f') lo |= unsigned(h - 'a' + 10);
                                else if (h >= 'A' && h <= 'F') lo |= unsigned(h - 'A' + 10);
                                else { ok = false; break; }
                            }
                            if (ok && lo >= 0xDC00 && lo <= 0xDFFF) {
                                unsigned full = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                                out.push_back(char(0xF0 | (full >> 18)));
                                out.push_back(char(0x80 | ((full >> 12) & 0x3F)));
                                out.push_back(char(0x80 | ((full >> 6) & 0x3F)));
                                out.push_back(char(0x80 | (full & 0x3F)));
                            } else {
                                pos_ = save;
                                out.push_back(char(0xE0 | (cp >> 12)));
                                out.push_back(char(0x80 | ((cp >> 6) & 0x3F)));
                                out.push_back(char(0x80 | (cp & 0x3F)));
                            }
                        } else {
                            out.push_back(char(0xE0 | (cp >> 12)));
                            out.push_back(char(0x80 | ((cp >> 6) & 0x3F)));
                            out.push_back(char(0x80 | (cp & 0x3F)));
                        }
                        break;
                    }
                    default: err = "invalid escape"; return false;
                }
            } else {
                if (c < 0x20) { err = "control character in string"; return false; }
                out.push_back(char(c));
            }
        }
        err = "unterminated string"; return false;
    }
    bool number(Json& out, std::string& err) {
        size_t start = pos_;
        if (s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') { err = "bad number"; return false; }
        if (s_[pos_] == '0') ++pos_;
        else while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        bool is_float = false;
        if (pos_ < s_.size() && s_[pos_] == '.') {
            is_float = true; ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') { err = "bad fraction"; return false; }
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
            is_float = true; ++pos_;
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') { err = "bad exponent"; return false; }
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        std::string token = s_.substr(start, pos_ - start);
        if (!is_float) {
            char* end = nullptr;
            errno = 0;
            long long v = std::strtoll(token.c_str(), &end, 10);
            if (end && *end == '\0' && errno != ERANGE) { out = Json::integer(v); return true; }
        }
        char* end = nullptr;
        double d = std::strtod(token.c_str(), &end);
        if (!end || *end != '\0') { err = "bad number token"; return false; }
        out = Json::number(d);
        return true;
    }
};
} // namespace

std::string Json::dump(bool pretty) const {
    std::string out;
    dump_value(*this, pretty, 0, out);
    return out;
}

bool Json::parse(const std::string& text, Json& out, std::string& error) {
    Parser p(text);
    return p.parse(out, error);
}

} // namespace statflow
