import sys
out = sys.argv[1]
n = int(sys.argv[2])
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write("id,name,region,amount,note\n")
    for i in range(n):
        f.write(f"{i},User{i % 1000},R{i % 7},{i % 100 - 50},note {i % 97}\n")
print("wrote", out, n)
