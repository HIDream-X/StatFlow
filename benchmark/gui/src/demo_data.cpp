#include "demo_data.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <sstream>

namespace fs = std::filesystem;

static const double kNaN = std::numeric_limits<double>::quiet_NaN();

static std::string trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n')) --b;
    return s.substr(a, b - a);
}

static bool readFile(const fs::path& p, std::string& out) {
    std::ifstream in(p, std::ios::binary);
    if (!in) return false;
    std::ostringstream ss;
    ss << in.rdbuf();
    out = ss.str();
    return true;
}

std::vector<std::vector<std::string>> parseCsvText(const std::string& text) {
    std::vector<std::vector<std::string>> rows;
    std::vector<std::string> row;
    std::string field;
    bool inQuotes = false;
    bool fieldStarted = false;
    size_t i = 0;
    size_t n = text.size();
    if (n >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) i = 3;
    auto endRow = [&]() {
        row.push_back(field);
        field.clear();
        fieldStarted = false;
        // Skip completely empty trailing line.
        if (!(row.size() == 1 && row[0].empty())) rows.push_back(row);
        row.clear();
    };
    while (i < n) {
        char c = text[i];
        if (inQuotes) {
            if (c == '"') {
                if (i + 1 < n && text[i + 1] == '"') {
                    field.push_back('"');
                    i += 2;
                    continue;
                }
                inQuotes = false;
                ++i;
                continue;
            }
            if (c == '\r' && i + 1 < n && text[i + 1] == '\n') {
                field.push_back('\n');
                i += 2;
                continue;
            }
            field.push_back(c);
            ++i;
            continue;
        }
        if (c == '"' && field.empty()) {
            inQuotes = true;
            fieldStarted = true;
            ++i;
            continue;
        }
        if (c == ',') {
            row.push_back(field);
            field.clear();
            fieldStarted = false;
            ++i;
            continue;
        }
        if (c == '\r') {
            ++i;
            continue;
        }
        if (c == '\n') {
            ++i;
            endRow();
            continue;
        }
        field.push_back(c);
        fieldStarted = true;
        ++i;
    }
    if (fieldStarted || !field.empty() || !row.empty()) endRow();
    return rows;
}

static int headerIndex(const std::vector<std::string>& header, const std::string& name) {
    for (size_t i = 0; i < header.size(); ++i) {
        if (trim(header[i]) == name) return (int)i;
    }
    return -1;
}

static std::string cell(const std::vector<std::string>& row, int idx) {
    if (idx < 0 || idx >= (int)row.size()) return "";
    return row[idx];
}

static double parseDoubleOrNaN(const std::string& s, bool* ok = nullptr) {
    std::string t = trim(s);
    if (t.empty()) {
        if (ok) *ok = false;
        return kNaN;
    }
    char* end = nullptr;
    double v = std::strtod(t.c_str(), &end);
    if (end == t.c_str() || *end != '\0') {
        if (ok) *ok = false;
        return kNaN;
    }
    if (ok) *ok = true;
    return v;
}

static bool parseInt(const std::string& s, int& out) {
    std::string t = trim(s);
    if (t.empty()) return false;
    char* end = nullptr;
    long v = std::strtol(t.c_str(), &end, 10);
    if (end == t.c_str() || *end != '\0') return false;
    out = (int)v;
    return true;
}

static std::vector<std::string> splitTabs(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : line) {
        if (c == '\t') {
            out.push_back(cur);
            cur.clear();
        } else if (c != '\r') {
            cur.push_back(c);
        }
    }
    out.push_back(cur);
    return out;
}

bool loadDemoData(const std::string& demoDir, DemoData& out, std::string& err) {
    out = DemoData();
    out.dataDir = demoDir;
    fs::path dir = fs::u8path(demoDir);

    std::string csvText;
    if (!readFile(dir / "acceptance.csv", csvText)) {
        err = "缺少示例文件 demo/acceptance.csv";
        return false;
    }
    out.acceptanceBytes = (long long)csvText.size();

    std::string dictText;
    if (readFile(dir / "acceptance_dict.json", dictText)) {
        size_t p = dictText.find("\"dictionary_version\"");
        if (p != std::string::npos) {
            size_t q1 = dictText.find('"', dictText.find(':', p));
            if (q1 != std::string::npos) {
                size_t q2 = dictText.find('"', q1 + 1);
                if (q2 != std::string::npos) out.dictionaryVersion = dictText.substr(q1 + 1, q2 - q1 - 1);
            }
        }
    }

    auto rows = parseCsvText(csvText);
    if (rows.size() < 2) {
        err = "示例 CSV 没有逻辑记录";
        return false;
    }
    const auto& hdr = rows[0];
    out.acceptanceColumns = (int)hdr.size();
    int cId = headerIndex(hdr, "编号");
    int cDur = headerIndex(hdr, "时长秒");
    int cAmt = headerIndex(hdr, "金额");
    int cTools = headerIndex(hdr, "常用工具");
    int cT1 = headerIndex(hdr, "T1");
    int cT2 = headerIndex(hdr, "T2");
    int cT3 = headerIndex(hdr, "T3");
    int cNote = headerIndex(hdr, "备注");
    if (cId < 0) {
        err = "示例 CSV 缺少 编号 列";
        return false;
    }
    for (size_t r = 1; r < rows.size(); ++r) {
        const auto& row = rows[r];
        if (row.size() == 1 && trim(row[0]).empty()) continue;
        SurveyRecord rec;
        rec.id = cell(row, cId);
        rec.durationRaw = cell(row, cDur);
        rec.amountRaw = cell(row, cAmt);
        rec.toolsRaw = cell(row, cTools);
        rec.toolsCol = rec.toolsRaw;
        rec.t1Raw = cell(row, cT1);
        rec.t2Raw = cell(row, cT2);
        rec.t3Raw = cell(row, cT3);
        rec.note = cell(row, cNote);
        rec.amount = parseDoubleOrNaN(rec.amountRaw, &rec.amountValid);
        rec.duration = parseDoubleOrNaN(rec.durationRaw, &rec.durationValid);
        rec.t1Valid = parseInt(rec.t1Raw, rec.t1);
        rec.t2Valid = parseInt(rec.t2Raw, rec.t2);
        rec.t3Valid = parseInt(rec.t3Raw, rec.t3);
        out.records.push_back(rec);
    }

    std::string rulesText;
    if (readFile(dir / "screening_rules.tsv", rulesText)) {
        auto lines = parseCsvText(""); // keep parser out of this path; split manually
        (void)lines;
        std::istringstream ls(rulesText);
        std::string line;
        bool first = true;
        while (std::getline(ls, line)) {
            line = trim(line);
            if (line.empty()) continue;
            if (first) {
                first = false;
                if (line.find("rule_id") == 0) continue;
            }
            auto t = splitTabs(line);
            if (t.size() < 6) continue;
            ScreeningRule rule;
            rule.id = trim(t[0]);
            rule.name = trim(t[1]);
            rule.column = trim(t[2]);
            rule.op = trim(t[3]);
            rule.value = parseDoubleOrNaN(t[4]);
            rule.message = trim(t[5]);
            out.rules.push_back(rule);
        }
    }

    std::string engText;
    if (!readFile(dir / "example_engines.csv", engText)) {
        err = "缺少示例文件 demo/example_engines.csv";
        return false;
    }
    auto erows = parseCsvText(engText);
    if (erows.size() < 2) {
        err = "示例引擎数据为空";
        return false;
    }
    const auto& eh = erows[0];
    int eDataset = headerIndex(eh, "dataset_id");
    int eLabel = headerIndex(eh, "dataset_label");
    int eFile = headerIndex(eh, "file_size_bytes");
    int eMethod = headerIndex(eh, "method_id");
    int eName = headerIndex(eh, "method_name");
    int eShort = headerIndex(eh, "short_name");
    int eConfig = headerIndex(eh, "config_id");
    int eStatus = headerIndex(eh, "status");
    int eNv = headerIndex(eh, "n_valid");
    int eNp = headerIndex(eh, "n_planned");
    int eCq1 = headerIndex(eh, "core_q1_ms");
    int eCm = headerIndex(eh, "core_median_ms");
    int eCq3 = headerIndex(eh, "core_q3_ms");
    int ePq1 = headerIndex(eh, "proc_q1_ms");
    int ePm = headerIndex(eh, "proc_median_ms");
    int ePq3 = headerIndex(eh, "proc_q3_ms");
    int eEq1 = headerIndex(eh, "e2e_q1_ms");
    int eEm = headerIndex(eh, "e2e_median_ms");
    int eEq3 = headerIndex(eh, "e2e_q3_ms");
    int ePmax = headerIndex(eh, "peak_max_mb");
    int ePmed = headerIndex(eh, "peak_median_mb");
    int eIqr = headerIndex(eh, "rel_iqr");
    int eSrc = headerIndex(eh, "source");
    int eNote = headerIndex(eh, "note");
    for (size_t r = 1; r < erows.size(); ++r) {
        const auto& row = erows[r];
        if (row.empty() || trim(cell(row, eMethod)).empty()) continue;
        EngineRow e;
        e.datasetId = cell(row, eDataset);
        e.datasetLabel = cell(row, eLabel);
        e.fileSizeBytes = std::atoll(cell(row, eFile).c_str());
        e.methodId = cell(row, eMethod);
        e.methodName = cell(row, eName);
        e.shortName = cell(row, eShort);
        e.configId = cell(row, eConfig);
        e.status = cell(row, eStatus);
        e.nValid = std::atoi(cell(row, eNv).c_str());
        e.nPlanned = std::atoi(cell(row, eNp).c_str());
        e.coreQ1 = parseDoubleOrNaN(cell(row, eCq1));
        e.coreMed = parseDoubleOrNaN(cell(row, eCm));
        e.coreQ3 = parseDoubleOrNaN(cell(row, eCq3));
        e.procQ1 = parseDoubleOrNaN(cell(row, ePq1));
        e.procMed = parseDoubleOrNaN(cell(row, ePm));
        e.procQ3 = parseDoubleOrNaN(cell(row, ePq3));
        e.e2eQ1 = parseDoubleOrNaN(cell(row, eEq1));
        e.e2eMed = parseDoubleOrNaN(cell(row, eEm));
        e.e2eQ3 = parseDoubleOrNaN(cell(row, eEq3));
        e.peakMaxMb = parseDoubleOrNaN(cell(row, ePmax));
        e.peakMedMb = parseDoubleOrNaN(cell(row, ePmed));
        e.relIqr = parseDoubleOrNaN(cell(row, eIqr));
        e.source = cell(row, eSrc);
        e.note = cell(row, eNote);
        if (e.source.empty()) e.source = "示例";
        out.engines.push_back(e);
    }
    out.batches.push_back("示例批次 · 仅界面演示");
    for (const auto& e : out.engines) {
        bool found = false;
        for (const auto& d : out.datasets) {
            if (d.id == e.datasetId) {
                found = true;
                break;
            }
        }
        if (!found) {
            DatasetInfo d;
            d.id = e.datasetId;
            d.label = e.datasetLabel.empty() ? e.datasetId : e.datasetLabel;
            d.batchIndex = 0;
            out.datasets.push_back(d);
        }
    }
    out.loaded = !out.records.empty() && !out.engines.empty();
    if (!out.loaded) {
        err = "示例数据加载不完整";
        return false;
    }
    return true;
}
