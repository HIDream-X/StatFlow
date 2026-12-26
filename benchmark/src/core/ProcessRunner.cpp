#include "ProcessRunner.h"
#include "PathUtil.h"
#include <windows.h>
#include <psapi.h>
#include <tlhelp32.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <functional>
#include <map>
#include <vector>

namespace csvbench {
namespace {
std::wstring quote_wide(const std::wstring& s) {
    std::wstring out = L"\"";
    size_t backslashes = 0;
    for (wchar_t c : s) {
        if (c == L'\\') { ++backslashes; continue; }
        if (c == L'"') {
            out.append(backslashes * 2 + 1, L'\\');
            out.push_back(L'"');
            backslashes = 0;
        } else {
            out.append(backslashes, L'\\');
            backslashes = 0;
            out.push_back(c);
        }
    }
    out.append(backslashes * 2, L'\\');
    out.push_back(L'"');
    return out;
}

std::wstring make_temp_path(const wchar_t* suffix, unsigned long long counter) {
    wchar_t tmp[MAX_PATH + 1];
    DWORD n = GetTempPathW(MAX_PATH, tmp);
    std::wstring dir = (n > 0 && n <= MAX_PATH) ? std::wstring(tmp) : std::wstring(L".");
    if (!dir.empty() && dir.back() != L'\\' && dir.back() != L'/') dir.push_back(L'\\');
    wchar_t name[256];
    std::swprintf(name, 256, L"csvbench_child_%lu_%llu_%llu_%s",
                  static_cast<unsigned long>(GetCurrentProcessId()), counter,
                  static_cast<unsigned long long>(GetTickCount64()), suffix);
    return dir + name;
}

std::string read_handle_all(HANDLE h) {
    std::string out;
    LARGE_INTEGER zero{};
    SetFilePointerEx(h, zero, nullptr, FILE_BEGIN);
    char buf[8192];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) out.append(buf, got);
    return out;
}
double filetime_to_ms(const FILETIME& ft) {
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return static_cast<double>(u.QuadPart) / 10000.0;
}

bool thread_cpu_ms(DWORD tid, double& out_ms) {
    HANDLE h = OpenThread(THREAD_QUERY_LIMITED_INFORMATION, FALSE, tid);
    if (!h) return false;
    FILETIME creation{}, exit_t{}, kernel{}, user{};
    BOOL ok = GetThreadTimes(h, &creation, &exit_t, &kernel, &user);
    CloseHandle(h);
    if (!ok) return false;
    out_ms = filetime_to_ms(kernel) + filetime_to_ms(user);
    return true;
}

void sample_process_threads(DWORD pid, DWORD main_tid, DWORD& max_threads,
                            std::map<DWORD, double>& last_cpu_ms, double& main_last_ms) {
    DWORD count = 0;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap != INVALID_HANDLE_VALUE) {
        THREADENTRY32 te{};
        te.dwSize = sizeof(te);
        if (Thread32First(snap, &te)) {
            do {
                if (te.dwSize >= FIELD_OFFSET(THREADENTRY32, th32OwnerProcessID) + sizeof(te.th32OwnerProcessID) &&
                    te.th32OwnerProcessID == pid) {
                    ++count;
                    double cpu = 0.0;
                    if (thread_cpu_ms(te.th32ThreadID, cpu)) {
                        if (te.th32ThreadID == main_tid) main_last_ms = cpu;
                        else last_cpu_ms[te.th32ThreadID] = cpu;
                    }
                }
                te.dwSize = sizeof(te);
            } while (Thread32Next(snap, &te));
        }
        CloseHandle(snap);
    }
    if (count > max_threads) max_threads = count;
}

} // namespace

ChildProcessResult run_child_capture_args(const std::vector<std::string>& args_utf8) {
    return run_child_capture_args_timed(args_utf8, 60000);
}

ChildProcessResult run_child_capture_args_timed(const std::vector<std::string>& args_utf8, long long timeout_ms) {
    return run_child_capture_args_timed_observed(args_utf8, timeout_ms, false);
}

ChildProcessResult run_child_capture_args_timed_observed(const std::vector<std::string>& args_utf8, long long timeout_ms,
                                                          bool sample_threads) {
    static unsigned long long counter = 0;
    ChildProcessResult res;
    res.observation.requested = sample_threads;
    if (args_utf8.empty()) { res.launch_error = "empty command"; return res; }
    std::wstring cmd;
    for (size_t i = 0; i < args_utf8.size(); ++i) {
        if (i) cmd.push_back(L' ');
        cmd += quote_wide(utf8_to_wide(args_utf8[i]));
    }
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    unsigned long long seq = ++counter;
    std::wstring out_path = make_temp_path(L"out.txt", seq);
    std::wstring err_path = make_temp_path(L"err.txt", seq);
    HANDLE out_h = CreateFileW(out_path.c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_TEMPORARY, nullptr);
    HANDLE err_h = CreateFileW(err_path.c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_TEMPORARY, nullptr);
    if (out_h == INVALID_HANDLE_VALUE || err_h == INVALID_HANDLE_VALUE) {
        if (out_h != INVALID_HANDLE_VALUE) CloseHandle(out_h);
        if (err_h != INVALID_HANDLE_VALUE) CloseHandle(err_h);
        res.launch_error = "cannot create temp capture files";
        return res;
    }
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags |= STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdOutput = out_h;
    si.hStdError = err_h;
    si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> cmd_buf(cmd.begin(), cmd.end());
    cmd_buf.push_back(L'\0');
    auto t0 = std::chrono::steady_clock::now();
    BOOL ok = CreateProcessW(nullptr, cmd_buf.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    if (!ok) {
        DWORD e = GetLastError();
        CloseHandle(out_h); CloseHandle(err_h);
        DeleteFileW(out_path.c_str()); DeleteFileW(err_path.c_str());
        res.launch_error = "CreateProcessW failed, GetLastError=" + std::to_string(e);
        return res;
    }
    res.started = true;
    CloseHandle(pi.hThread);
    DWORD wait_ms = timeout_ms > 0 ? static_cast<DWORD>(timeout_ms) : INFINITE;
    if (sample_threads) {
        auto obs_start = std::chrono::steady_clock::now();
        DWORD max_threads = 0;
        std::map<DWORD, double> last_cpu;
        double main_last_ms = 0.0;
        int samples = 0;
        for (;;) {
            sample_process_threads(pi.dwProcessId, pi.dwThreadId, max_threads, last_cpu, main_last_ms);
            ++samples;
            DWORD w = WaitForSingleObject(pi.hProcess, 2);
            if (w == WAIT_OBJECT_0) break;
            if (timeout_ms > 0) {
                auto el = std::chrono::duration_cast<std::chrono::milliseconds>(
                    std::chrono::steady_clock::now() - obs_start).count();
                if (el >= timeout_ms) {
                    res.timed_out = true;
                    TerminateProcess(pi.hProcess, 124);
                    WaitForSingleObject(pi.hProcess, 5000);
                    break;
                }
            }
        }
        res.observation.sampled = true;
        res.observation.max_os_threads = static_cast<int>(max_threads);
        res.observation.max_extra_threads = max_threads > 1 ? static_cast<int>(max_threads) - 1 : 0;
        res.observation.samples = samples;
        res.observation.main_cpu_ms = main_last_ms;
        int active = 0;
        for (const auto& kv : last_cpu) {
            res.observation.extra_thread_cpu_ms.push_back(kv.second);
            res.observation.extra_cpu_total_ms += kv.second;
            if (kv.second >= res.observation.active_threshold_ms) ++active;
        }
        std::sort(res.observation.extra_thread_cpu_ms.begin(), res.observation.extra_thread_cpu_ms.end(),
                  std::greater<double>());
        res.observation.active_extra_threads = active;
    } else {
        DWORD w = WaitForSingleObject(pi.hProcess, wait_ms);
        if (w == WAIT_TIMEOUT) {
            res.timed_out = true;
            TerminateProcess(pi.hProcess, 124);
            WaitForSingleObject(pi.hProcess, 5000);
        }
    }
    auto t1 = std::chrono::steady_clock::now();
    res.wall_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    DWORD code = 0;
    GetExitCodeProcess(pi.hProcess, &code);
    res.exit_code = code;
    CloseHandle(pi.hProcess);
    res.stdout_text = read_handle_all(out_h);
    res.stderr_text = read_handle_all(err_h);
    CloseHandle(out_h); CloseHandle(err_h);
    DeleteFileW(out_path.c_str()); DeleteFileW(err_path.c_str());
    return res;
}

static long long read_memory_counter(bool peak) {
    PROCESS_MEMORY_COUNTERS pmc{};
    pmc.cb = sizeof(pmc);
    if (!GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc))) return -1;
    return static_cast<long long>(peak ? pmc.PeakWorkingSetSize : pmc.WorkingSetSize);
}

long long current_peak_ws_bytes() { return read_memory_counter(true); }
long long current_working_set_bytes() { return read_memory_counter(false); }

static std::wstring module_file_name() {
    std::vector<wchar_t> buf(32768);
    DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
    if (n == 0 || n >= buf.size()) return std::wstring();
    return std::wstring(buf.data(), n);
}

std::string get_executable_path() {
    std::wstring path = module_file_name();
    return path.empty() ? std::string() : wide_to_utf8(path);
}

std::string get_executable_dir() {
    std::wstring path = module_file_name();
    if (path.empty()) return std::string(".");
    size_t p = path.find_last_of(L"\\/");
    if (p == std::wstring::npos) return std::string(".");
    return wide_to_utf8(path.substr(0, p));
}

} // namespace csvbench
