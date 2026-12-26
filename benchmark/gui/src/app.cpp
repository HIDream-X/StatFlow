#include "app.h"

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <limits>
#include <sstream>

static const double kNaN = std::numeric_limits<double>::quiet_NaN();

std::string fmt(const char* f, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, f);
    vsnprintf(buf, sizeof(buf), f, ap);
    va_end(ap);
    return std::string(buf);
}

static bool finiteNum(double v) { return std::isfinite(v); }

void initAppState(AppState& app) {
    app = AppState();
    auto now = std::time(nullptr);
    std::tm tmv{};
#if defined(_WIN32)
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    char buf[64];
    std::strftime(buf, sizeof(buf), "%Y-%m-%d %H:%M:%S", &tmv);
    app.generatedAt = buf;
}

bool loadSample(AppState& app, const std::string& demoDir) {
    std::string err;
    DemoData d;
    if (!loadDemoData(demoDir, d, err)) {
        app.sampleLoaded = false;
        app.demo.error = err;
        setToast(app, "示例数据加载失败：" + err);
        return false;
    }
    app.demo = d;
    app.sampleLoaded = true;
    app.decisions.assign(app.demo.records.size(), kDecisionUndecided);
    app.batchIdx = 0;
    app.datasetIdx = 0;
    app.taskIdx = 0;
    app.timeOpt = 0;
    app.selectedMethod.clear();
    app.appliedMethod.clear();
    app.detailOpen = false;
    app.selectedRecord = -1;
    for (int i = 0; i < (int)app.demo.records.size(); ++i) {
        if (app.demo.records[i].id == "005") app.selectedRecord = i;
    }
    if (app.selectedRecord < 0 && !app.demo.records.empty()) app.selectedRecord = 0;
    return true;
}

const char* screenName(Screen s) {
    switch (s) {
        case Screen::PerfLab: return "perf";
        case Screen::ResourceThreads: return "resource";
        case Screen::History: return "history";
        case Screen::DataTypes: return "datatypes";
        case Screen::Review: return "review";
        case Screen::Analysis: return "analysis";
        case Screen::ReportPreview: return "report";
    }
    return "perf";
}

const char* screenLabel(Screen s) {
    switch (s) {
        case Screen::PerfLab: return "引擎对比";
        case Screen::ResourceThreads: return "资源与线程";
        case Screen::History: return "历史记录";
        case Screen::DataTypes: return "数据与题型";
        case Screen::Review: return "问卷复核";
        case Screen::Analysis: return "统计分析";
        case Screen::ReportPreview: return "报告预览";
    }
    return "";
}

const char* modeLabel(Mode m) {
    switch (m) {
        case Mode::Quick: return "快速分析";
        case Mode::Recommended: return "推荐后分析";
        case Mode::Custom: return "自定义实验";
    }
    return "";
}

const char* priorityLabel(Priority p) {
    switch (p) {
        case Priority::Speed: return "速度优先";
        case Priority::Memory: return "内存优先";
        case Priority::Custom: return "自定义";
    }
    return "";
}

const char* timeOptionLabel(int opt) {
    switch (opt) {
        case 0: return "核心耗时";
        case 1: return "进程总耗时";
        case 2: return "端到端耗时";
    }
    return "";
}

const char* timeOptionUnit(int opt) {
    (void)opt;
    return "ms";
}

double rowTimeQ1(const EngineRow& r, int timeOpt) {
    if (timeOpt == 0) return r.coreQ1;
    if (timeOpt == 1) return r.procQ1;
    return r.e2eQ1;
}
double rowTimeMed(const EngineRow& r, int timeOpt) {
    if (timeOpt == 0) return r.coreMed;
    if (timeOpt == 1) return r.procMed;
    return r.e2eMed;
}
double rowTimeQ3(const EngineRow& r, int timeOpt) {
    if (timeOpt == 0) return r.coreQ3;
    if (timeOpt == 1) return r.procQ3;
    return r.e2eQ3;
}

bool rowIsComplete(const EngineRow& r) {
    return r.status == "complete" && r.nPlanned > 0 && r.nValid == r.nPlanned;
}

bool rowHasTimeMetric(const EngineRow& r, int timeOpt) {
    return finiteNum(rowTimeQ1(r, timeOpt)) && finiteNum(rowTimeMed(r, timeOpt)) && finiteNum(rowTimeQ3(r, timeOpt));
}

double rowThroughputMBps(const EngineRow& r, int timeOpt) {
    double med = rowTimeMed(r, timeOpt);
    if (!finiteNum(med) || med <= 0.0 || r.fileSizeBytes <= 0) return kNaN;
    return ((double)r.fileSizeBytes / 1000000.0) / (med / 1000.0);
}

std::string datasetIdForIndex(const AppState& app, int datasetIdx) {
    if (datasetIdx < 0 || datasetIdx >= (int)app.demo.datasets.size()) return "";
    return app.demo.datasets[datasetIdx].id;
}

int datasetIndexForId(const AppState& app, const std::string& id) {
    for (int i = 0; i < (int)app.demo.datasets.size(); ++i) {
        if (app.demo.datasets[i].id == id) return i;
    }
    return -1;
}

std::vector<const EngineRow*> filteredRows(const AppState& app) {
    std::vector<const EngineRow*> out;
    std::string ds = datasetIdForIndex(app, app.datasetIdx);
    for (const auto& e : app.demo.engines) {
        if (e.datasetId == ds) out.push_back(&e);
    }
    return out;
}

void onBatchChanged(AppState& app) {
    // Only one demo batch exists; keep the dependent selection valid if more are added.
    app.datasetIdx = 0;
    app.selectedMethod.clear();
    app.detailOpen = false;
}

void onDatasetChanged(AppState& app) {
    app.selectedMethod.clear();
    app.detailOpen = false;
}

void onTaskChanged(AppState& app) {
    if (app.taskIdx == 1) {
        app.timeOpt = 2; // product task only exposes end-to-end timing
    } else if (app.timeOpt == 2) {
        app.timeOpt = 0;
    }
    app.selectedMethod.clear();
    app.detailOpen = false;
}

Recommendation computeRecommendation(const AppState& app, const std::vector<const EngineRow*>& rows) {
    Recommendation rec;
    double ew[3];
    if (app.priority == Priority::Speed) {
        ew[0] = 100; ew[1] = 0; ew[2] = 0;
    } else if (app.priority == Priority::Memory) {
        ew[0] = 0; ew[1] = 100; ew[2] = 0;
    } else {
        double s = app.customW[0] + app.customW[1] + app.customW[2];
        if (s <= 0.0) {
            ew[0] = 50; ew[1] = 30; ew[2] = 20;
            rec.weightsReset = true;
        } else {
            ew[0] = app.customW[0] / s * 100.0;
            ew[1] = app.customW[1] / s * 100.0;
            ew[2] = app.customW[2] / s * 100.0;
        }
    }
    for (int i = 0; i < 3; ++i) rec.effW[i] = ew[i];

    struct Cand {
        const EngineRow* row;
        double t, m, iqr;
        double st = 0, sm = 0, si = 0, score = 0;
    };
    std::vector<Cand> elig;
    std::vector<std::string> overBudget, incomplete, missing;
    for (const EngineRow* r : rows) {
        if (!rowIsComplete(*r)) {
            incomplete.push_back(r->methodId);
            continue;
        }
        if (!rowHasTimeMetric(*r, app.timeOpt) || !finiteNum(r->peakMaxMb) || !finiteNum(r->peakMedMb) || !finiteNum(r->relIqr)) {
            missing.push_back(r->methodId);
            continue;
        }
        if (!rec.hasMinPeak || r->peakMaxMb < rec.minPeakMb) {
            rec.minPeakMb = r->peakMaxMb;
            rec.hasMinPeak = true;
        }
        if (r->peakMaxMb > (double)app.budgetMB + 1e-9) {
            overBudget.push_back(fmt("%s（%.1f MB）", r->methodId.c_str(), r->peakMaxMb));
            continue;
        }
        Cand c;
        c.row = r;
        c.t = rowTimeMed(*r, app.timeOpt);
        c.m = r->peakMedMb;
        c.iqr = r->relIqr;
        elig.push_back(c);
    }

    auto joinIds = [](const std::vector<std::string>& v) {
        std::string s;
        for (size_t i = 0; i < v.size(); ++i) {
            if (i) s += "、";
            s += v[i];
        }
        return s;
    };
    std::string ex;
    ex = fmt("筛选后 %d 个配置：%d 个合格", (int)rows.size(), (int)elig.size());
    if (!overBudget.empty()) ex += "；超预算 " + joinIds(overBudget);
    if (!incomplete.empty()) ex += "；非完整组 " + joinIds(incomplete);
    if (!missing.empty()) ex += "；缺少指标 " + joinIds(missing);
    rec.exclusionSummary = ex;

    if (elig.empty()) {
        rec.hasCandidate = false;
        if (!rec.hasMinPeak) {
            rec.reason = "当前筛选没有完整且指标齐全的候选方案，无法推荐。";
        } else if (!overBudget.empty()) {
            rec.reason = fmt("无符合预算的候选方案：预算 %.0f MB 低于全部合格候选的峰值最大值（最低 %.1f MB）。将预算提高到 ≥ %.1f MB 或调整筛选后可重新比较。",
                             (double)app.budgetMB, rec.minPeakMb, rec.minPeakMb);
        } else {
            rec.reason = "当前筛选没有可参与推荐的完整候选。";
        }
        return rec;
    }

    auto maxOf = [&](int which) {
        double m = -1e300;
        for (auto& c : elig) {
            double v = which == 0 ? c.t : (which == 1 ? c.m : c.iqr);
            if (v > m) m = v;
        }
        return m;
    };
    auto minOf = [&](int which) {
        double m = 1e300;
        for (auto& c : elig) {
            double v = which == 0 ? c.t : (which == 1 ? c.m : c.iqr);
            if (v < m) m = v;
        }
        return m;
    };
    double maxT = maxOf(0), minT = minOf(0);
    double maxM = maxOf(1), minM = minOf(1);
    double maxI = maxOf(2), minI = minOf(2);
    auto norm = [](double cur, double mn, double mx) {
        if (mx - mn <= 1e-12) return 1.0;
        return (mx - cur) / (mx - mn);
    };
    for (auto& c : elig) {
        c.st = norm(c.t, minT, maxT);
        c.sm = norm(c.m, minM, maxM);
        c.si = norm(c.iqr, minI, maxI);
        c.score = (ew[0] * c.st + ew[1] * c.sm + ew[2] * c.si) / 100.0 * 100.0;
        rec.eligibleIds.push_back(c.row->methodId);
    }
    std::sort(elig.begin(), elig.end(), [](const Cand& a, const Cand& b) {
        if (std::fabs(a.score - b.score) > 1e-9) return a.score > b.score;
        return a.row->methodId < b.row->methodId;
    });

    if (elig.size() == 1) {
        rec.hasCandidate = true;
        rec.single = true;
        rec.recommendedId = elig[0].row->methodId;
        rec.sTime = elig[0].st;
        rec.sMem = elig[0].sm;
        rec.sIqr = elig[0].si;
        rec.score = kNaN;
        rec.reason = fmt("仅 1 个合格方案（%s）在预算 %.0f MB 内：只说明其具备候选资格，不计算综合优势，也不伪造排名。",
                         rec.recommendedId.c_str(), (double)app.budgetMB);
        return rec;
    }

    rec.hasCandidate = true;
    rec.single = false;
    rec.recommendedId = elig[0].row->methodId;
    rec.score = elig[0].score;
    rec.sTime = elig[0].st;
    rec.sMem = elig[0].sm;
    rec.sIqr = elig[0].si;
    for (size_t i = 1; i < elig.size(); ++i) {
        if (std::fabs(elig[i].score - elig[0].score) <= 1e-9) rec.ties.push_back(elig[i].row->methodId);
    }
    std::string pname = app.priority == Priority::Speed ? "速度优先" : (app.priority == Priority::Memory ? "内存优先" : "综合评分");
    if (app.priority == Priority::Speed) {
        rec.reason = fmt("%s：在预算 %.0f MB 内的 %d 个合格候选中按%s中位数升序，推荐 %s（%.1f ms）。",
                         pname.c_str(), (double)app.budgetMB, (int)elig.size(), timeOptionLabel(app.timeOpt),
                         rec.recommendedId.c_str(), rowTimeMed(*elig[0].row, app.timeOpt));
    } else if (app.priority == Priority::Memory) {
        rec.reason = fmt("%s：在预算 %.0f MB 内的 %d 个合格候选中按内存中位数升序，推荐 %s（%.1f MB）。",
                         pname.c_str(), (double)app.budgetMB, (int)elig.size(),
                         rec.recommendedId.c_str(), elig[0].row->peakMedMb);
    } else {
        rec.reason = fmt("在预算 %.0f MB 内的 %d 个合格候选中按综合分排序，推荐 %s（%.2f 分；权重 耗时 %.0f%% / 内存 %.0f%% / 波动 %.0f%%）。",
                         (double)app.budgetMB, (int)elig.size(), rec.recommendedId.c_str(), rec.score,
                         ew[0], ew[1], ew[2]);
    }
    if (!rec.ties.empty()) {
        rec.reason += " 与 " + joinIds(rec.ties) + " 并列（容差 1e-9）。";
    }
    return rec;
}

std::string chosenMethodId(const AppState& app, const Recommendation& rec) {
    if (!app.selectedMethod.empty()) return app.selectedMethod;
    return rec.recommendedId;
}

std::vector<const ScreeningRule*> recordHits(const AppState& app, const SurveyRecord& rec) {
    std::vector<const ScreeningRule*> hits;
    for (const auto& rule : app.demo.rules) {
        double v = 0;
        bool valid = false;
        if (rule.column == "时长秒" || rule.column == "col02") {
            v = rec.duration;
            valid = rec.durationValid;
        } else if (rule.column == "金额" || rule.column == "col03") {
            v = rec.amount;
            valid = rec.amountValid;
        }
        if (!valid) continue;
        bool hit = false;
        if (rule.op == "lt") hit = v < rule.value;
        else if (rule.op == "le") hit = v <= rule.value;
        else if (rule.op == "gt") hit = v > rule.value;
        else if (rule.op == "ge") hit = v >= rule.value;
        else if (rule.op == "eq") hit = std::fabs(v - rule.value) < 1e-12;
        if (hit) hits.push_back(&rule);
    }
    return hits;
}

ReviewCounts computeReviewCounts(const AppState& app) {
    ReviewCounts c;
    c.total = (int)app.demo.records.size();
    for (int i = 0; i < c.total; ++i) {
        int d = i < (int)app.decisions.size() ? app.decisions[i] : kDecisionUndecided;
        if (d == kDecisionExcluded) {
            c.excluded++;
        } else {
            c.active++;
            bool hit = !recordHits(app, app.demo.records[i]).empty();
            if (hit && d == kDecisionUndecided) c.pending++;
            if (d == kDecisionRetained) c.retained++;
        }
    }
    return c;
}

void setRecordDecision(AppState& app, int recordIndex, int decision) {
    if (recordIndex < 0 || recordIndex >= (int)app.decisions.size()) return;
    app.decisions[recordIndex] = decision;
}

bool recordDecisionIsExcluded(const AppState& app, int recordIndex) {
    return recordIndex >= 0 && recordIndex < (int)app.decisions.size() && app.decisions[recordIndex] == kDecisionExcluded;
}

static double quantileType7(std::vector<double> v, double p) {
    if (v.empty()) return kNaN;
    std::sort(v.begin(), v.end());
    int n = (int)v.size();
    if (n == 1) return v[0];
    double h = (n - 1) * p;
    int lo = (int)std::floor(h);
    int hi = std::min(lo + 1, n - 1);
    double frac = h - lo;
    return v[lo] + frac * (v[hi] - v[lo]);
}

static AmountSummary summarizeValues(std::vector<double> v) {
    AmountSummary s;
    if (v.empty()) return s;
    s.valid = true;
    s.n = (int)v.size();
    double sum = 0;
    for (double x : v) sum += x;
    s.mean = sum / s.n;
    double ss = 0;
    for (double x : v) ss += (x - s.mean) * (x - s.mean);
    s.var = s.n > 1 ? ss / (s.n - 1) : 0.0;
    s.sd = s.n > 1 ? std::sqrt(s.var) : 0.0;
    s.median = quantileType7(v, 0.5);
    s.q1 = quantileType7(v, 0.25);
    s.q3 = quantileType7(v, 0.75);
    s.min = *std::min_element(v.begin(), v.end());
    s.max = *std::max_element(v.begin(), v.end());
    return s;
}

ReportStats computeReportStats(const AppState& app) {
    ReportStats out;
    std::vector<double> amounts;
    std::vector<std::array<double, 3>> rows;
    for (int i = 0; i < (int)app.demo.records.size(); ++i) {
        if (recordDecisionIsExcluded(app, i)) continue;
        const auto& rec = app.demo.records[i];
        if (rec.amountValid) amounts.push_back(rec.amount);
        if (rec.t1Valid && rec.t2Valid && rec.t3Valid) {
            // T2 is reverse-scored with 6 - raw, as declared in acceptance_dict.json.
            rows.push_back({(double)rec.t1, 6.0 - (double)rec.t2, (double)rec.t3});
        }
    }
    out.amount = summarizeValues(amounts);
    out.alphaN = (int)rows.size();
    if (rows.size() < 2) {
        out.alphaValid = false;
        out.alphaReason = "有效样本不足 2，不可计算 α";
        return out;
    }
    int k = 3;
    std::vector<double> totals(rows.size(), 0.0);
    double sumItemVar = 0;
    for (int j = 0; j < k; ++j) {
        std::vector<double> item;
        for (size_t i = 0; i < rows.size(); ++i) {
            double x = rows[i][j];
            item.push_back(x);
            totals[i] += x;
        }
        double mean = 0;
        for (double x : item) mean += x;
        mean /= item.size();
        double ss = 0;
        for (double x : item) ss += (x - mean) * (x - mean);
        sumItemVar += ss / (item.size() - 1);
    }
    AmountSummary tot = summarizeValues(totals);
    if (!(tot.var > 1e-12)) {
        out.alphaValid = false;
        out.alphaReason = "总分方差为 0，不可计算 α";
        return out;
    }
    out.alphaValid = true;
    out.alpha = (double)k / (k - 1.0) * (1.0 - sumItemVar / tot.var);
    out.alphaReason = "示例数据为完美相关，α=1 仅用于验算";
    return out;
}

void setToast(AppState& app, const std::string& msg) {
    app.toast = msg;
    app.toastUntil = ImGui::GetTime() + 4.5;
    std::printf("[toast] %s\n", msg.c_str());
}

void applyScenario(AppState& app) {
    const std::string& sc = app.scenario;
    if (sc == "default") return;
    if (!app.sampleLoaded) return;
    auto findRecord = [&](const std::string& id) {
        for (int i = 0; i < (int)app.demo.records.size(); ++i)
            if (app.demo.records[i].id == id) return i;
        return -1;
    };
    if (sc == "exclude005") {
        app.screen = Screen::Review;
        int i = findRecord("005");
        if (i >= 0) {
            app.selectedRecord = i;
            setRecordDecision(app, i, kDecisionExcluded);
        }
    } else if (sc == "undo005") {
        app.screen = Screen::Review;
        int i = findRecord("005");
        if (i >= 0) {
            app.selectedRecord = i;
            setRecordDecision(app, i, kDecisionUndecided);
        }
    } else if (sc == "retain005") {
        app.screen = Screen::Review;
        int i = findRecord("005");
        if (i >= 0) {
            app.selectedRecord = i;
            setRecordDecision(app, i, kDecisionRetained);
        }
    } else if (sc == "budget50") {
        app.screen = Screen::PerfLab;
        app.budgetMB = 50.0f;
    } else if (sc == "budget40") {
        app.screen = Screen::PerfLab;
        app.budgetMB = 40.0f;
    } else if (sc == "budget42") {
        app.screen = Screen::PerfLab;
        app.budgetMB = 42.0f;
    } else if (sc == "incomplete") {
        app.screen = Screen::PerfLab;
        int idx = datasetIndexForId(app, "ds_incomplete");
        if (idx >= 0) app.datasetIdx = idx;
    } else if (sc == "selectA") {
        app.screen = Screen::PerfLab;
        app.selectedMethod = "A";
    } else if (sc == "report_default") {
        app.screen = Screen::ReportPreview;
    } else if (sc == "report_excluded") {
        int i = findRecord("005");
        if (i >= 0) setRecordDecision(app, i, kDecisionExcluded);
        app.screen = Screen::ReportPreview;
    } else if (sc == "speed200") {
        app.screen = Screen::PerfLab;
        app.priority = Priority::Speed;
    } else if (sc == "memory200") {
        app.screen = Screen::PerfLab;
        app.priority = Priority::Memory;
    } else if (sc == "empty") {
        app.screen = Screen::PerfLab;
        app.sampleLoaded = false;
    } else if (sc == "applyB") {
        app.screen = Screen::PerfLab;
    } else if (sc == "placeholder_resource") {
        app.screen = Screen::ResourceThreads;
    } else if (sc == "placeholder_history") {
        app.screen = Screen::History;
    } else if (sc == "placeholder_datatypes") {
        app.screen = Screen::DataTypes;
    } else if (sc == "placeholder_analysis") {
        app.screen = Screen::Analysis;
    }
}

static std::string jsonEscape(const std::string& s) {
    std::string o;
    for (char c : s) {
        switch (c) {
            case '"': o += "\\\""; break;
            case '\\': o += "\\\\"; break;
            case '\n': o += "\\n"; break;
            case '\r': o += "\\r"; break;
            case '\t': o += "\\t"; break;
            default:
                if ((unsigned char)c < 0x20) o += fmt("\\u%04x", (unsigned char)c);
                else o.push_back(c);
        }
    }
    return o;
}

void writeEvidenceJson(const AppState& app, const std::string& path, const std::string& extra) {
    auto rows = filteredRows(app);
    Recommendation rec = computeRecommendation(app, rows);
    ReviewCounts cnt = computeReviewCounts(app);
    ReportStats st = computeReportStats(app);
    std::string chosen = chosenMethodId(app, rec);
    std::ostringstream os;
    os << "{\n";
    os << "  \"role\": \"member4_stage1_ui_demo\",\n";
    os << "  \"note\": \"界面示例证据；示例数据非实测、非调研结论\",\n";
    os << "  \"screen\": \"" << screenName(app.screen) << "\",\n";
    os << "  \"screen_label\": \"" << jsonEscape(screenLabel(app.screen)) << "\",\n";
    os << "  \"sample_loaded\": " << (app.sampleLoaded ? "true" : "false") << ",\n";
    os << "  \"scenario\": \"" << jsonEscape(app.scenario) << "\",\n";
    os << "  \"scale\": " << app.scale << ",\n";
    os << "  \"dataset\": \"" << jsonEscape(datasetIdForIndex(app, app.datasetIdx)) << "\",\n";
    os << "  \"task\": \"" << (app.taskIdx == 0 ? "benchmark" : "product") << "\",\n";
    os << "  \"time_option\": \"" << timeOptionLabel(app.timeOpt) << "\",\n";
    os << "  \"budget_mb\": " << app.budgetMB << ",\n";
    os << "  \"priority\": \"" << priorityLabel(app.priority) << "\",\n";
    os << "  \"chosen_method\": \"" << jsonEscape(chosen) << "\",\n";
    os << "  \"applied_method\": \"" << jsonEscape(app.appliedMethod) << "\",\n";
    os << "  \"recommendation\": {\n";
    os << "    \"has_candidate\": " << (rec.hasCandidate ? "true" : "false") << ",\n";
    os << "    \"single\": " << (rec.single ? "true" : "false") << ",\n";
    os << "    \"id\": \"" << jsonEscape(rec.recommendedId) << "\",\n";
    if (std::isfinite(rec.score)) os << "    \"score\": " << rec.score << ",\n";
    else os << "    \"score\": null,\n";
    os << "    \"reason\": \"" << jsonEscape(rec.reason) << "\",\n";
    os << "    \"exclusion_summary\": \"" << jsonEscape(rec.exclusionSummary) << "\",\n";
    os << "    \"eligible_ids\": [";
    for (size_t i = 0; i < rec.eligibleIds.size(); ++i) {
        if (i) os << ", ";
        os << "\"" << rec.eligibleIds[i] << "\"";
    }
    os << "]\n  },\n";
    os << "  \"review\": {\"total\": " << cnt.total << ", \"pending\": " << cnt.pending
       << ", \"excluded\": " << cnt.excluded << ", \"active\": " << cnt.active << ", \"retained\": " << cnt.retained << "},\n";
    os << "  \"report_preview\": {\"amount_n\": " << st.amount.n;
    if (st.amount.valid) {
        os << ", \"mean\": " << st.amount.mean << ", \"sample_variance\": " << st.amount.var
           << ", \"median\": " << st.amount.median << ", \"q1\": " << st.amount.q1 << ", \"q3\": " << st.amount.q3;
    }
    os << ", \"alpha_valid\": " << (st.alphaValid ? "true" : "false");
    if (st.alphaValid) os << ", \"alpha\": " << st.alpha;
    os << ", \"alpha_n\": " << st.alphaN << "},\n";
    os << "  \"engine_rows\": " << rows.size() << ",\n";
    if (!extra.empty()) os << "  \"extra\": " << extra << ",\n";
    os << "  \"record_decisions\": [";
    for (size_t i = 0; i < app.decisions.size(); ++i) {
        if (i) os << ", ";
        os << "{\"id\": \"" << app.demo.records[i].id << "\", \"decision\": " << app.decisions[i] << "}";
    }
    os << "]\n}\n";
    std::ofstream f(path, std::ios::binary);
    f << os.str();
}
