#include "csv.hpp"
#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <chrono>
#include <cstdio>
#include <atomic>
#include <string>
#include <thread>

static size_t peak_ws() {
    PROCESS_MEMORY_COUNTERS pmc{};
    pmc.cb = sizeof(pmc);
    if (!GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc))) return 0;
    return pmc.PeakWorkingSetSize;
}

static unsigned count_own_threads() {
    DWORD pid = GetCurrentProcessId();
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    THREADENTRY32 te{}; te.dwSize = sizeof(te);
    unsigned n = 0;
    if (Thread32First(snap, &te)) {
        do { if (te.th32OwnerProcessID == pid) ++n; } while (Thread32Next(snap, &te));
    }
    CloseHandle(snap);
    return n;
}

struct Res { size_t rows; long long sum; double ms; size_t workers; unsigned max_threads; unsigned before_threads; };

static Res run(const std::string& path, bool threading, size_t req, bool no_header) {
    auto fmt = csv::CSVFormat().threading(threading).no_header();
    if (threading && req > 0) {
        fmt.speculative_parallel_threads(req);
        fmt.speculative_parallel_min_bytes(1);
    }
    unsigned before_t = count_own_threads();
    std::atomic<unsigned> max_t{before_t};
    std::atomic<bool> stop{false};
    std::thread sampler([&] {
        while (!stop.load(std::memory_order_relaxed)) {
            unsigned t = count_own_threads();
            unsigned prev = max_t.load(std::memory_order_relaxed);
            while (t > prev && !max_t.compare_exchange_weak(prev, t)) {}
            Sleep(2);
        }
    });
    auto t0 = std::chrono::steady_clock::now();
    csv::CSVReader reader(path, fmt);
    size_t rows = 0; long long sum = 0; bool first = true;
    for (auto& row : reader) {
        if (first) { first = false; continue; }
        rows++;
        sum += row[3].get<long long>();
    }
    auto t1 = std::chrono::steady_clock::now();
    stop.store(true, std::memory_order_relaxed);
    sampler.join();
    double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    size_t w = reader.parse_worker_count();
    return {rows, sum, ms, w, max_t.load(), before_t};
}

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    std::string path = argv[1];
    std::printf("hardware_concurrency=%u baseline_threads=%u\n",
                std::thread::hardware_concurrency(), count_own_threads());

    Res s = run(path, false, 0, true);
    std::printf("sync rows=%zu sum=%lld ms=%.3f requested_threads=0 parse_worker_count=%zu threads_before=%u max_os_threads=%u\n",
                s.rows, s.sum, s.ms, s.workers, s.before_threads, s.max_threads);

    for (size_t req : {size_t(1), size_t(2), size_t(4), size_t(8)}) {
        Res r = run(path, true, req, true);
        std::printf("threaded req=%zu rows=%zu sum=%lld ms=%.3f parse_worker_count=%zu threads_before=%u max_os_threads=%u\n",
                    req, r.rows, r.sum, r.ms, r.workers, r.before_threads, r.max_threads);
    }
    std::printf("peak_ws_bytes=%zu\n", peak_ws());
    return 0;
}
