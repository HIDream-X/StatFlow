#pragma once
#include <string>
#include <utility>
#include <vector>

namespace statflow {

// Minimal ordered JSON value used for StatFlow results and events.
class Json {
public:
    enum class Type { Null, Bool, Int, Double, String, Array, Object };

    Type type = Type::Null;
    bool bval = false;
    long long ival = 0;
    double dval = 0.0;
    std::string sval;
    std::vector<Json> arr;
    std::vector<std::pair<std::string, Json>> obj;

    Json() = default;
    static Json null() { return Json(); }
    static Json boolean(bool v) { Json j; j.type = Type::Bool; j.bval = v; return j; }
    static Json integer(long long v) { Json j; j.type = Type::Int; j.ival = v; return j; }
    static Json number(double v) { Json j; j.type = Type::Double; j.dval = v; return j; }
    static Json string(const std::string& v) { Json j; j.type = Type::String; j.sval = v; return j; }
    static Json array() { Json j; j.type = Type::Array; return j; }
    static Json object() { Json j; j.type = Type::Object; return j; }

    bool is_null() const { return type == Type::Null; }
    bool is_object() const { return type == Type::Object; }
    bool is_array() const { return type == Type::Array; }
    bool is_string() const { return type == Type::String; }
    bool is_number() const { return type == Type::Int || type == Type::Double; }
    bool is_bool() const { return type == Type::Bool; }

    Json& push(const Json& v) { arr.push_back(v); return arr.back(); }
    Json& set(const std::string& key, const Json& v) {
        for (auto& kv : obj) if (kv.first == key) { kv.second = v; return kv.second; }
        obj.emplace_back(key, v);
        return obj.back().second;
    }
    const Json* find(const std::string& key) const {
        if (type != Type::Object) return nullptr;
        for (const auto& kv : obj) if (kv.first == key) return &kv.second;
        return nullptr;
    }
    Json* find_mut(const std::string& key) {
        if (type != Type::Object) return nullptr;
        for (auto& kv : obj) if (kv.first == key) return &kv.second;
        return nullptr;
    }
    bool has(const std::string& key) const { return find(key) != nullptr; }
    std::string get_string(const std::string& key, const std::string& def = "") const {
        const Json* p = find(key);
        return (p && p->type == Type::String) ? p->sval : def;
    }
    long long get_int(const std::string& key, long long def = 0) const {
        const Json* p = find(key);
        if (!p) return def;
        if (p->type == Type::Int) return p->ival;
        if (p->type == Type::Double) return static_cast<long long>(p->dval);
        return def;
    }
    double get_number(const std::string& key, double def = 0.0) const {
        const Json* p = find(key);
        if (!p) return def;
        if (p->type == Type::Int) return static_cast<double>(p->ival);
        if (p->type == Type::Double) return p->dval;
        return def;
    }
    bool get_bool(const std::string& key, bool def = false) const {
        const Json* p = find(key);
        return (p && p->type == Type::Bool) ? p->bval : def;
    }

    std::string dump(bool pretty = false) const;
    static bool parse(const std::string& text, Json& out, std::string& error);
};

} // namespace statflow
