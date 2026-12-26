#pragma once
#include <string>
#include <vector>

// Stage-1 demo data types. All data loaded here is marked "示例" and is not a
// real measurement or a real survey conclusion.

struct SurveyRecord {
    std::string id;
    std::string durationRaw;
    std::string amountRaw;
    std::string toolsRaw;
    std::string t1Raw, t2Raw, t3Raw;
    std::string note;
    std::string toolsCol;
    double amount = 0.0;
    bool amountValid = false;
    double duration = 0.0;
    bool durationValid = false;
    int t1 = 0, t2 = 0, t3 = 0;
    bool t1Valid = false, t2Valid = false, t3Valid = false;
};

struct ScreeningRule {
    std::string id;
    std::string name;
    std::string column;
    std::string op;
    double value = 0.0;
    std::string message;
};

struct EngineRow {
    std::string datasetId;
    std::string datasetLabel;
    std::string methodId;
    std::string methodName;
    std::string shortName;
    std::string configId;
    std::string status; // complete | incomplete | failed | unsupported
    int nValid = 0;
    int nPlanned = 0;
    long long fileSizeBytes = 0;
    // Missing numeric values are represented as NaN.
    double coreQ1 = 0, coreMed = 0, coreQ3 = 0;
    double procQ1 = 0, procMed = 0, procQ3 = 0;
    double e2eQ1 = 0, e2eMed = 0, e2eQ3 = 0;
    double peakMaxMb = 0, peakMedMb = 0, relIqr = 0;
    std::string source;
    std::string note;
};

struct DatasetInfo {
    std::string id;
    std::string label;
    int batchIndex = 0;
};

struct DemoData {
    std::vector<EngineRow> engines;
    std::vector<DatasetInfo> datasets;
    std::vector<std::string> batches;
    std::vector<SurveyRecord> records;
    std::vector<ScreeningRule> rules;
    std::string dictionaryVersion = "acceptance-dict-v1";
    long long acceptanceBytes = 0;
    int acceptanceColumns = 8;
    std::string sourceTag = "示例";
    std::string dataDir;
    bool loaded = false;
    std::string error;
};

// Parse RFC4180-like UTF-8 CSV (quotes, doubled quotes, embedded newlines).
std::vector<std::vector<std::string>> parseCsvText(const std::string& text);

// Reads demo/acceptance.csv, demo/screening_rules.tsv, demo/example_engines.csv.
bool loadDemoData(const std::string& demoDir, DemoData& out, std::string& err);
