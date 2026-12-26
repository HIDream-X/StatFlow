#pragma once
#include "demo_data.h"
#include "imgui.h"
#include <array>
#include <string>
#include <vector>

enum class Screen {
    PerfLab = 0,
    ResourceThreads,
    History,
    DataTypes,
    Review,
    Analysis,
    ReportPreview
};

enum class Mode { Quick = 0, Recommended = 1, Custom = 2 };
enum class Priority { Speed = 0, Memory = 1, Custom = 2 };

constexpr int kDecisionUndecided = 0;
constexpr int kDecisionRetained = 1;
constexpr int kDecisionExcluded = 2;

struct ReviewCounts {
    int total = 0;
    int pending = 0;
    int excluded = 0;
    int active = 0;
    int retained = 0;
};

struct AmountSummary {
    bool valid = false;
    int n = 0;
    double mean = 0, var = 0, sd = 0, median = 0, q1 = 0, q3 = 0, min = 0, max = 0;
};

struct ReportStats {
    AmountSummary amount;
    bool alphaValid = false;
    double alpha = 0;
    int alphaN = 0;
    std::string alphaReason;
};

struct Recommendation {
    bool hasCandidate = false;
    bool single = false;
    std::string recommendedId;
    double score = 0;
    double sTime = 0, sMem = 0, sIqr = 0;
    double effW[3] = {50, 30, 20};
    bool weightsReset = false;
    std::string reason;
    std::string exclusionSummary;
    double minPeakMb = 0;
    bool hasMinPeak = false;
    std::vector<std::string> ties;
    std::vector<std::string> eligibleIds;
};

struct AppState {
    bool sampleLoaded = false;
    Screen screen = Screen::PerfLab;
    Mode mode = Mode::Custom;

    int batchIdx = 0;
    int datasetIdx = 0;
    int taskIdx = 0;   // 0 = benchmark task, 1 = product task
    int timeOpt = 0;   // 0 = core ms, 1 = process total ms, 2 = end-to-end ms

    int chartTab = 0;  // 0 elapsed, 1 throughput, 2 memory, 3 stability
    int memUnit = 0;   // 0 MB, 1 x file size

    float budgetMB = 200.0f;
    Priority priority = Priority::Custom;
    float customW[3] = {50.0f, 30.0f, 20.0f};
    std::string selectedMethod; // explicit user choice; empty = follow recommendation
    std::string appliedMethod;
    bool detailOpen = false;
    std::string detailMethod;

    int selectedRecord = -1;
    std::vector<int> decisions;

    float scale = 1.0f;
    bool navOverlayOpen = false;
    std::string toast;
    double toastUntil = 0.0;
    std::string generatedAt;

    DemoData demo;

    bool captureRequested = false;
    std::string capturePath;
    int captureFrames = 4;
    std::string evidencePath;
    bool selftest = false;
    std::string scenario = "default";
    bool interactiveSmoke = false;
};

// app.cpp
void initAppState(AppState& app);
bool loadSample(AppState& app, const std::string& demoDir);
const char* screenName(Screen s);
const char* screenLabel(Screen s);
const char* modeLabel(Mode m);
const char* priorityLabel(Priority p);
const char* timeOptionLabel(int opt);
const char* timeOptionUnit(int opt);
double rowTimeQ1(const EngineRow& r, int timeOpt);
double rowTimeMed(const EngineRow& r, int timeOpt);
double rowTimeQ3(const EngineRow& r, int timeOpt);
bool rowIsComplete(const EngineRow& r);
bool rowHasTimeMetric(const EngineRow& r, int timeOpt);
double rowThroughputMBps(const EngineRow& r, int timeOpt);
std::string datasetIdForIndex(const AppState& app, int datasetIdx);
int datasetIndexForId(const AppState& app, const std::string& id);
std::vector<const EngineRow*> filteredRows(const AppState& app);
void onBatchChanged(AppState& app);
void onDatasetChanged(AppState& app);
void onTaskChanged(AppState& app);
Recommendation computeRecommendation(const AppState& app, const std::vector<const EngineRow*>& rows);
std::string chosenMethodId(const AppState& app, const Recommendation& rec);
std::vector<const ScreeningRule*> recordHits(const AppState& app, const SurveyRecord& rec);
ReviewCounts computeReviewCounts(const AppState& app);
void setRecordDecision(AppState& app, int recordIndex, int decision);
bool recordDecisionIsExcluded(const AppState& app, int recordIndex);
ReportStats computeReportStats(const AppState& app);
void applyScenario(AppState& app);
bool runSelfTest(const std::string& reportPath, std::string& consoleOut);
std::string fmt(const char* f, ...);
void setToast(AppState& app, const std::string& msg);
void writeEvidenceJson(const AppState& app, const std::string& path, const std::string& extra);
