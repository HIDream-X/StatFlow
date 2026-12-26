#pragma once
#include <string>
#include <vector>

namespace csvbench {

struct ThreadObservation {
    bool requested = false;
    bool sampled = false;
    int max_os_threads = 0;       // including main/calling thread
    int max_extra_threads = 0;    // max_os_threads - 1
    int active_extra_threads = 0; // extra threads with total CPU time >= threshold_ms
    double active_threshold_ms = 5.0;
    double main_cpu_ms = 0.0;
    double extra_cpu_total_ms = 0.0;
    std::vector<double> extra_thread_cpu_ms;
    double sample_interval_ms = 2.0;
    int samples = 0;
};

struct ChildProcessResult {
    bool started = false;
    bool timed_out = false;
    unsigned long exit_code = 0;
    std::string stdout_text;
    std::string stderr_text;
    double wall_ms = 0.0;
    std::string launch_error;
    ThreadObservation observation;
};

// Runs a child process with UTF-8 arguments (converted to UTF-16 command line on Windows).
ChildProcessResult run_child_capture_args(const std::vector<std::string>& args_utf8);
ChildProcessResult run_child_capture_args_timed(const std::vector<std::string>& args_utf8, long long timeout_ms);
ChildProcessResult run_child_capture_args_timed_observed(const std::vector<std::string>& args_utf8,
                                                          long long timeout_ms, bool sample_threads);
long long current_peak_ws_bytes();
long long current_working_set_bytes();
std::string get_executable_dir();
std::string get_executable_path();

} // namespace csvbench
