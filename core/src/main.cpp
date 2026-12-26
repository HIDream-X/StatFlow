#include "ops.h"
#include "support/util.h"
#include "support/pathutil.h"
#include <windows.h>
#include <shellapi.h>
#include <fcntl.h>
#include <io.h>
#include <cstdio>
#include <string>
#include <vector>

namespace {

BOOL WINAPI ctrl_handler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT || type == CTRL_CLOSE_EVENT) {
        statflow::g_cancel_flag = true;
        return TRUE;
    }
    return FALSE;
}

void print_help() {
    std::printf(
        "StatFlowCli %s (schema %s)\n"
        "Usage:\n"
        "  StatFlowCli.exe --version | --help\n"
        "  StatFlowCli.exe list-engines [--input <csv>] --out <json> [--request-id <id>]\n"
        "  StatFlowCli.exe preview --input <csv> --out <json> [--max-records <1..100>] [--request-id <id>]\n"
        "  StatFlowCli.exe trial --input <csv> --engine <A-F> --out <json> [--config-id <id>]\n"
        "                        [--max-records <1..1000000>] [--request-id <id>]\n"
        "  StatFlowCli.exe read-records --input <csv> --engine <A-F> --out <json> [--config-id <id>]\n"
        "                        [--max-records <n>] [--batch-rows <n>] [--records-out <jsonl>] [--request-id <id>]\n"
        "  StatFlowCli.exe analyze --input <csv> --dict <dict.json> --engine <A-F> --out <json> [--config-id <id>]\n"
        "                        [--review-log <jsonl>] [--request-id <id>]\n"
        "  StatFlowCli.exe export --analysis <analysis.json> --format html --out <report.html>\n"
        "                        [--result-json <envelope.json>] [--request-id <id>]\n"
        "  StatFlowCli.exe recommend --summary <summary.csv> --out <json> [--dataset-id <id>] [--input <csv>]\n"
        "                        [--batch-id <id>] [--budget-mb <n>] [--priority balanced|speed|memory]\n"
        "                        [--weights <speed,memory,iqr>] [--request-id <id>]\n",
        statflow::kProductVersion, statflow::kSchemaVersion);
}

} // namespace

int main() {
    statflow::init_program_start();
    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    _setmode(_fileno(stdout), _O_BINARY);

    int argc = 0;
    LPWSTR* wargv = CommandLineToArgvW(GetCommandLineW(), &argc);
    std::vector<std::string> args;
    if (wargv) {
        for (int i = 0; i < argc; ++i) args.push_back(statflow::wide_to_utf8(wargv[i]));
        LocalFree(wargv);
    }
    if (args.size() < 2) {
        print_help();
        return 2;
    }
    const std::string cmd = args[1];
    if (cmd == "--version" || cmd == "-V") {
        std::printf("StatFlowCli %s (%s)\n", statflow::kProductVersion, statflow::kSchemaVersion);
        return 0;
    }
    if (cmd == "--help" || cmd == "-h" || cmd == "help") {
        print_help();
        return 0;
    }
    if (cmd != "list-engines" && cmd != "preview" && cmd != "trial" && cmd != "read-records" &&
        cmd != "analyze" && cmd != "export" && cmd != "recommend") {
        std::fprintf(stderr, "error: E_UNKNOWN_OPERATION: unknown command: %s\n", cmd.c_str());
        return 2;
    }
    statflow::OptMap opts;
    for (size_t i = 2; i < args.size(); ++i) {
        const std::string& a = args[i];
        if (a.rfind("--", 0) != 0) {
            std::fprintf(stderr, "error: E_ARG: unexpected argument: %s\n", a.c_str());
            return 2;
        }
        std::string key = a.substr(2);
        if (i + 1 >= args.size()) {
            std::fprintf(stderr, "error: E_ARG: missing value for %s\n", a.c_str());
            return 2;
        }
        opts[key] = args[++i];
    }
    try {
        if (cmd == "list-engines") return statflow::cmd_list_engines(opts);
        if (cmd == "preview") return statflow::cmd_preview(opts);
        if (cmd == "trial") return statflow::cmd_trial(opts);
        if (cmd == "analyze") return statflow::cmd_analyze(opts);
        if (cmd == "export") return statflow::cmd_export(opts);
        if (cmd == "recommend") return statflow::cmd_recommend(opts);
        return statflow::cmd_read_records(opts);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "error: E_INTERNAL: %s\n", e.what());
        return 8;
    } catch (...) {
        std::fprintf(stderr, "error: E_INTERNAL: unknown exception\n");
        return 8;
    }
}
