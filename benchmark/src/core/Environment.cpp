#include "Environment.h"
#include "Model.h"
#include "PathUtil.h"
#include "ProcessRunner.h"
#include "Sha256.h"
#include <windows.h>
#include <cstdlib>
#include <cstdio>
#include <vector>

namespace csvbench {
namespace {
std::string read_reg_string(HKEY root, const char* subkey, const char* value) {
    char buf[1024];
    DWORD size = sizeof(buf);
    DWORD type = 0;
    LONG rc = RegGetValueA(root, subkey, value, RRF_RT_REG_SZ, &type, buf, &size);
    if (rc != ERROR_SUCCESS) return std::string();
    std::string s(buf);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\0')) s.pop_back();
    return s;
}

int physical_core_count() {
    DWORD len = 0;
    GetLogicalProcessorInformation(nullptr, &len);
    if (len == 0) return 0;
    std::vector<char> buf(len);
    if (!GetLogicalProcessorInformation(reinterpret_cast<PSYSTEM_LOGICAL_PROCESSOR_INFORMATION>(buf.data()), &len))
        return 0;
    int count = 0;
    size_t entry = sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION);
    size_t n = len / entry;
    auto* p = reinterpret_cast<PSYSTEM_LOGICAL_PROCESSOR_INFORMATION>(buf.data());
    for (size_t i = 0; i < n; ++i) if (p[i].Relationship == RelationProcessorCore) ++count;
    return count;
}

std::string trim_ascii(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n')) --b;
    return s.substr(a, b - a);
}

struct PyVersions { std::string python = "unknown", impl = "unknown", pandas = "unknown", numpy = "unknown"; };

PyVersions query_python_versions() {
    PyVersions v;
    const char* envpy = std::getenv("CSVBENCH_PYTHON");
    std::string py = (envpy && *envpy) ? envpy : "python";
    const char* code =
        "import sys,json\n"
        "try:\n"
        " import pandas,numpy\n"
        " print(json.dumps({'python':sys.version.split()[0],'impl':sys.implementation.name,'pandas':pandas.__version__,'numpy':numpy.__version__}))\n"
        "except Exception as e:\n"
        " try:\n"
        "  print(json.dumps({'python':sys.version.split()[0],'impl':sys.implementation.name,'pandas':'unknown','numpy':'unknown'}))\n"
        " except Exception:\n"
        "  print('{}')\n";
    ChildProcessResult r = run_child_capture_args({py, "-c", code});
    if (!r.started || r.timed_out) return v;
    std::string payload = r.stdout_text;
    while (!payload.empty() && (payload.back() == '\n' || payload.back() == '\r' || payload.back() == ' ')) payload.pop_back();
    size_t nl = payload.find_last_of('\n');
    if (nl != std::string::npos) payload = payload.substr(nl + 1);
    Json j;
    std::string err;
    if (Json::parse(payload, j, err) && j.is_object()) {
        v.python = j.get_string("python", "unknown");
        v.impl = j.get_string("impl", "unknown");
        v.pandas = j.get_string("pandas", "unknown");
        v.numpy = j.get_string("numpy", "unknown");
    }
    return v;
}
} // namespace

EnvironmentInfo capture_environment(int random_seed) {
    EnvironmentInfo info;
    // OS
    std::string build_str = read_reg_string(HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion", "CurrentBuildNumber");
    std::string product = read_reg_string(HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion", "ProductName");
    int build = 0;
    try { build = build_str.empty() ? 0 : std::stoi(build_str); } catch (...) { build = 0; }
    std::string os_name = (build >= 22000) ? "Windows 11" : (product.empty() ? "Windows" : product);
    std::string os_ver = build > 0 ? ("10.0." + std::to_string(build)) : "unknown";
    std::string arch = sizeof(void*) == 8 ? "x64" : "x86";

    // CPU
    std::string cpu_model = trim_ascii(read_reg_string(HKEY_LOCAL_MACHINE, "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", "ProcessorNameString"));
    if (cpu_model.empty()) {
        const char* ident = std::getenv("PROCESSOR_IDENTIFIER");
        cpu_model = ident ? ident : "unknown";
    }
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
    int logical = static_cast<int>(si.dwNumberOfProcessors);
    int physical = physical_core_count();
    if (physical <= 0) physical = logical;

    // Memory / power
    MEMORYSTATUSEX ms{};
    ms.dwLength = sizeof(ms);
    GlobalMemoryStatusEx(&ms);
    long long total_mem = static_cast<long long>(ms.ullTotalPhys);
    SYSTEM_POWER_STATUS pwr{};
    bool on_ac = false;
    if (GetSystemPowerStatus(&pwr) && pwr.ACLineStatus == 1) on_ac = true;

    // Compiler / build
    std::string compiler_version = __VERSION__;
#ifdef CSVBENCH_BUILD_TYPE
    std::string build_type = CSVBENCH_BUILD_TYPE;
#else
    std::string build_type = "Release";
#endif
#ifdef CSVBENCH_CMAKE_VERSION
    std::string cmake_version = CSVBENCH_CMAKE_VERSION;
#else
    std::string cmake_version = "unknown";
#endif
    std::string compiler_flags = build_type == "Release" ? "-O3 -DNDEBUG (CMake Release)" : build_type;

    PyVersions py = query_python_versions();

    // Libraries
    Json csvp = Json::object();
    csvp.set("name", Json::string("vincentlaucsb/csv-parser"));
    csvp.set("version", Json::string("5.10.1"));
    csvp.set("commit", Json::string("5749e7bc5fda8897dc3fdb2073aa25c2f1400217"));
    csvp.set("license", Json::string("MIT"));
    csvp.set("threading_enabled", Json::boolean(true));
    Json pandas = Json::object();
    pandas.set("name", Json::string("pandas"));
    pandas.set("version", Json::string(py.pandas));
    pandas.set("license", Json::string("BSD-3-Clause"));
    Json numpy = Json::object();
    numpy.set("name", Json::string("numpy"));
    numpy.set("version", Json::string(py.numpy));
    numpy.set("license", Json::string("BSD-3-Clause"));

    // Environment ID derived from the captured fields, stable for same machine + build.
    std::string seed = os_name + "|" + os_ver + "|" + arch + "|" + cpu_model + "|" + std::to_string(physical) + "|" +
                       std::to_string(logical) + "|" + std::to_string(total_mem) + "|" +
                       "GCC (MinGW-w64)|" + compiler_version + "|x86_64-ucrt-posix-seh|" + std::string(kCoreVersion) + "|" +
                       py.python + "|" + py.pandas + "|" + py.numpy + "|csv-parser@5749e7bc5fda8897dc3fdb2073aa25c2f1400217|" +
                       "ac=" + std::string(on_ac ? "1" : "0") + "|seed=" + std::to_string(random_seed);
    std::string env_id = "env_" + sha256_hex(seed).substr(0, 12);

    Json env = Json::object();
    env.set("schema_version", Json::string(kSchemaVersion));
    env.set("environment_id", Json::string(env_id));
    env.set("sample_only", Json::boolean(false));
    env.set("captured_at_utc", Json::string(now_utc_iso()));
    Json os = Json::object();
    os.set("name", Json::string(os_name));
    os.set("version", Json::string(os_ver));
    os.set("arch", Json::string(arch));
    env.set("os", os);
    Json cpu = Json::object();
    cpu.set("model", Json::string(cpu_model));
    cpu.set("physical_cores", Json::integer(physical));
    cpu.set("logical_processors", Json::integer(logical));
    env.set("cpu", cpu);
    Json mem = Json::object();
    mem.set("total_bytes", Json::integer(total_mem));
    env.set("memory", mem);
    Json power = Json::object();
    power.set("on_ac", Json::boolean(on_ac));
    env.set("power", power);
    Json comp = Json::object();
    comp.set("family", Json::string("GCC (MinGW-w64)"));
    comp.set("version", Json::string(compiler_version));
    comp.set("target", Json::string("x86_64-ucrt-posix-seh"));
    env.set("compiler", comp);
    Json buildj = Json::object();
    buildj.set("core_version", Json::string(kCoreVersion));
    buildj.set("build_type", Json::string(build_type));
    buildj.set("arch", Json::string(arch));
    buildj.set("cxx_standard", Json::string("c++17"));
    buildj.set("cmake_version", Json::string(cmake_version));
    buildj.set("compiler_flags", Json::string(compiler_flags));
    env.set("build", buildj);
    Json pyj = Json::object();
    pyj.set("version", Json::string(py.python));
    pyj.set("implementation", Json::string(py.impl));
    env.set("python", pyj);
    Json libs = Json::array();
    libs.push(csvp); libs.push(pandas); libs.push(numpy);
    env.set("libraries", libs);
    env.set("random_seed", Json::integer(random_seed));
    env.set("cache_policy", Json::string("warmup_then_repeated_reads"));
    Json notes = Json::array();
    notes.push(Json::string("captured by CsvBenchCli; no personal paths or identifiers"));
    notes.push(Json::string("MinGW-w64 g++ is used as the local C++ toolchain instead of MSVC"));
    env.set("notes", notes);

    info.json = env;
    info.environment_id = env_id;
    return info;
}

} // namespace csvbench
