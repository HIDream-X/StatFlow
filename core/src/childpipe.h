#pragma once
#include <string>
#include <vector>
#include <windows.h>

namespace statflow {

// Child process with an incremental stdout pipe (JSON Lines) and stderr redirected to a log file,
// so machine data (stdout) and human logs (stderr) stay separated.
class ChildPipe {
public:
    ChildPipe() = default;
    ~ChildPipe();
    ChildPipe(const ChildPipe&) = delete;
    ChildPipe& operator=(const ChildPipe&) = delete;

    bool start(const std::vector<std::string>& args_utf8, const std::string& stderr_log_path, std::string& err);
    // Reads one line (without trailing LF/CR). Returns false at EOF (err empty) or on read error (err set).
    bool read_line(std::string& line, std::string& err);
    bool wait_exit(int& exit_code, long long timeout_ms);
    void terminate();
    void close_handles();

    bool started() const { return process_ != nullptr; }
    unsigned long pid() const { return pid_; }
    long long stderr_log_size();
    std::string stderr_log_path() const { return stderr_path_; }

private:
    HANDLE read_ = nullptr;
    HANDLE write_ = nullptr;
    HANDLE process_ = nullptr;
    DWORD pid_ = 0;
    std::string buf_;
    std::string stderr_path_;
    bool eof_ = false;
};

} // namespace statflow
