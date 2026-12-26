import subprocess, sys, time, json
exe = sys.argv[1]
args = sys.argv[2:]
t0 = time.perf_counter()
p = subprocess.run([exe] + args, capture_output=True, text=True)
wall = time.perf_counter() - t0
print(json.dumps({"wall_ms": wall * 1000, "returncode": p.returncode,
                  "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}))
