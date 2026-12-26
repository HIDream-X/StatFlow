#include "childpipe.h"
#include "support/pathutil.h"
#include <cstdio>

namespace statflow {
namespace {

std::wstring quote_wide(const std::wstring& s) {
    if (!s.empty() && s.find_first_of(L" \t\"") == std::wstring::npos) return s;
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

} // namespace

ChildPipe::~ChildPipe() {
    if (process_) {
        DWORD w = WaitForSingleObject(process_, 0);
        if (w == WAIT_TIMEOUT) {
            TerminateProcess(process_, 137);
            WaitForSingleObject(process_, 5000);
        }
    }
    close_handles();
}

void ChildPipe::close_handles() {
    if (read_) { CloseHandle(read_); read_ = nullptr; }
    if (write_) { CloseHandle(write_); write_ = nullptr; }
    if (process_) { CloseHandle(process_); process_ = nullptr; }
    pid_ = 0;
}

bool ChildPipe::start(const std::vector<std::string>& args_utf8, const std::string& stderr_log_path,
                      std::string& err) {
    err.clear();
    close_handles();
    buf_.clear();
    eof_ = false;
    stderr_path_ = stderr_log_path;
    if (args_utf8.empty()) { err = "empty command"; return false; }
    std::wstring cmd;
    for (size_t i = 0; i < args_utf8.size(); ++i) {
        if (i) cmd.push_back(L' ');
        cmd += quote_wide(utf8_to_wide(args_utf8[i]));
    }
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;

    if (!CreatePipe(&read_, &write_, &sa, 1 << 20)) {
        err = "CreatePipe failed, GetLastError=" + std::to_string(GetLastError());
        close_handles();
        return false;
    }
    SetHandleInformation(read_, HANDLE_FLAG_INHERIT, 0);

    HANDLE nul = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa,
                             OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    HANDLE log_h = CreateFileW(utf8_to_wide(stderr_log_path).c_str(), GENERIC_WRITE,
                               FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, CREATE_ALWAYS,
                               FILE_ATTRIBUTE_TEMPORARY, nullptr);
    if (nul == INVALID_HANDLE_VALUE || log_h == INVALID_HANDLE_VALUE) {
        err = "cannot create child std handles";
        if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
        if (log_h != INVALID_HANDLE_VALUE) CloseHandle(log_h);
        close_handles();
        return false;
    }

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdInput = nul;
    si.hStdOutput = write_;
    si.hStdError = log_h;
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> cmd_buf(cmd.begin(), cmd.end());
    cmd_buf.push_back(L'\0');
    BOOL ok = CreateProcessW(nullptr, cmd_buf.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr,
                             &si, &pi);
    CloseHandle(nul);
    CloseHandle(log_h);
    if (write_) { CloseHandle(write_); write_ = nullptr; }
    if (!ok) {
        err = "CreateProcessW failed, GetLastError=" + std::to_string(GetLastError());
        close_handles();
        return false;
    }
    CloseHandle(pi.hThread);
    process_ = pi.hProcess;
    pid_ = pi.dwProcessId;
    return true;
}

bool ChildPipe::read_line(std::string& line, std::string& err) {
    err.clear();
    line.clear();
    for (;;) {
        size_t nl = buf_.find('\n');
        if (nl != std::string::npos) {
            line = buf_.substr(0, nl);
            buf_.erase(0, nl + 1);
            if (!line.empty() && line.back() == '\r') line.pop_back();
            return true;
        }
        if (eof_) {
            if (!buf_.empty()) {
                line = buf_;
                buf_.clear();
                if (!line.empty() && line.back() == '\r') line.pop_back();
                return true;
            }
            return false;
        }
        if (!read_) return false;
        char tmp[16384];
        DWORD got = 0;
        BOOL ok = ReadFile(read_, tmp, sizeof(tmp), &got, nullptr);
        if (got > 0) {
            buf_.append(tmp, got);
            continue;
        }
        if (!ok) {
            DWORD e = GetLastError();
            if (e != ERROR_BROKEN_PIPE && e != ERROR_HANDLE_EOF) {
                err = "ReadFile failed, GetLastError=" + std::to_string(e);
            }
        }
        eof_ = true;
    }
}

bool ChildPipe::wait_exit(int& exit_code, long long timeout_ms) {
    exit_code = -1;
    if (!process_) return false;
    DWORD wait_ms = timeout_ms < 0 ? INFINITE : static_cast<DWORD>(timeout_ms);
    DWORD w = WaitForSingleObject(process_, wait_ms);
    if (w != WAIT_OBJECT_0) return false;
    DWORD code = 0;
    GetExitCodeProcess(process_, &code);
    exit_code = static_cast<int>(code);
    return true;
}

void ChildPipe::terminate() {
    if (!process_) return;
    DWORD w = WaitForSingleObject(process_, 0);
    if (w == WAIT_TIMEOUT) {
        TerminateProcess(process_, 137);
        WaitForSingleObject(process_, 5000);
    }
}

long long ChildPipe::stderr_log_size() {
    if (stderr_path_.empty()) return 0;
    WIN32_FILE_ATTRIBUTE_DATA d{};
    if (!GetFileAttributesExW(utf8_to_wide(stderr_path_).c_str(), GetFileExInfoStandard, &d)) return 0;
    return (static_cast<long long>(d.nFileSizeHigh) << 32) | static_cast<long long>(d.nFileSizeLow);
}

} // namespace statflow
