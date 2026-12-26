#include <windows.h>
#include <chrono>
#include <cstdio>
#include <string>

int main(int argc, char** argv) {
    if (argc < 3) return 2;
    std::string cmd = std::string("\"") + argv[1] + "\" ";
    for (int i = 2; i < argc; ++i) { cmd += "\""; cmd += argv[i]; cmd += "\" "; }
    std::string cmdline = cmd;
    STARTUPINFOA si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    auto t0 = std::chrono::steady_clock::now();
    BOOL ok = CreateProcessA(nullptr, &cmdline[0], nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);
    if (!ok) { std::printf("CreateProcess failed err=%lu\n", GetLastError()); return 3; }
    WaitForSingleObject(pi.hProcess, INFINITE);
    auto t1 = std::chrono::steady_clock::now();
    DWORD code = 0; GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    std::printf("child_exit=%lu wall_ms=%.3f\n", code, ms);
    return 0;
}
