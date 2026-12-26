# CSV 性能实验与复核指南

[返回项目首页](README.md) · [运行记录](experiments/results/) · [汇总脚本](experiments/stage6/build_tables.py)

这套实验回答两个不同的问题。基准实验比较读取方式在不同文件和资源条件下的表现。问卷端到端验证则把试读、选取读取方式和统计分析都纳入实际流程。两组数据的计时范围不同，请分别解读。

## 1. 先核对原始记录

在仓库根目录运行以下命令，使用 Python 标准库即可。

~~~powershell
python -X utf8 experiments/verify_results.py
~~~

| 批次 | 全部记录 | 有效正式记录 | 复核中位数组数 |
| --- | ---: | ---: | ---: |
| [初始基准](experiments/results/formal_20261221_a/) | 384 | 230 | 46 |
| [大规模数据](experiments/results/supp_large_20261221_b/) | 96 | 60 | 12 |
| [pandas 方案对照](experiments/results/supp_pandas_v2_20261221_b/) | 128 | 80 | 16 |
| [重复测量与稳定性](experiments/results/supp_stability_20261221_b/) | 180 | 144 | 12 |
| [线程数对照](experiments/results/supp_thread_20261221_b/) | 80 | 50 | 10 |
| **合计** | **868** | **564** | **96** |

每个批次的 runs.jsonl 保存逐次记录，summary.csv 保存分组汇总，checks.csv 保存校验结果。脚本使用 run_id 关联记录，检查批次内编号是否唯一、数据集和配置是否匹配。仅使用 phase 为 formal、valid 为真且 status 为 ok 的记录计算 elapsed_ms 的中位数。

预热记录与不支持的组合仍保留在文件中。不能把 unsupported 当作耗时为零。复核中位数只验证已有汇总，不会重新测量机器性能。

## 2. 六种读取方案

| 编号 | 实现 | 重点观察 |
| --- | --- | --- |
| A | C++ 原生流式 | 简单格式基线，注意引号与跨行字段的适用限制 |
| B | C++ 同步解析 | CSV 解析开销 |
| C | C++ 并行解析 | 线程开销和不同数据规模下的表现 |
| D | Python 标准库 csv | 逐行处理 |
| E | pandas 全量读取 | 全表加载的时间和峰值内存 |
| F | pandas 分块读取 | 块大小对耗时与内存的影响 |

在 [C++ 测试实现](benchmark/src/core/Targets.cpp) 和 [Python 工作进程](benchmark/src/python_worker.py) 中查看计算口径。比较时先核对 dataset_id、file_sha256 和 config_id，再区分 elapsed_ms 与 total_ms。后者覆盖的过程更长。

## 3. 从源码构建

Windows x64，CMake、Ninja 和支持 C++17 的 MinGW-w64。以下命令在仓库根目录执行。两个程序复用仓库内的 csv-parser 源码。

~~~powershell
cmake -S benchmark -B build/benchmark -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/benchmark --target CsvBenchCli -j 4
cmake -S core -B build/core -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/core --target StatFlowCli -j 4
~~~

前者用于基准实验，后者用于问卷读取与分析。需要使用 Python 读取方案时，请准备相应的 Python 和 pandas 环境。

生成一份独立的小型输入文件，便于检查数据生成器。请在新的输出目录中执行。

~~~powershell
New-Item -ItemType Directory -Path out/demo
python benchmark/tools/generate_data.py --data-type plain --rows 1000 --seed 20261221 --out out/demo/input.csv --manifest out/demo/manifest.json
~~~

## 4. 按阶段查找源码

| 工作内容 | 程序或目录 |
| --- | --- |
| 环境、进程与解析器探测 | [阶段 1](experiments/stage1_check/) |
| 生成边界样例、核对输入 | [阶段 2](experiments/stage2/) · [样例](benchmark/fixtures/demo/) |
| 基准程序集成、预实验 | [阶段 3](experiments/stage3/) · [阶段 4](experiments/stage4/) |
| 准备、执行、独立验证正式实验 | [阶段 5](experiments/stage5/) |
| 并行、稳定性、全量与分块读取、大文件补充实验 | [阶段 5.5](experiments/stage5_5/) · [补充汇总](experiments/results/supplementary_formal/) |
| 模拟问卷与参考答案 | [生成与核验](core/p1/tools/) · [验收样例](core/p1/fixtures/) |
| 读取器、统计量、推荐与导出验证 | [核心测试](core/tests/) |
| 早期界面和命令行一致性 | [界面实验代码](benchmark/gui/src/) · [联调脚本](experiments/evidence_5_8/tools/) |
| 端到端计时、独立复核 | [问卷实验](experiments/design_5_9/tools/) · [打包复查](experiments/stage5_9/) |
| 汇总与图表输入 | [阶段 6](experiments/stage6/) |

## 5. 复现边界

历史脚本保留原批次命名与工作目录约定。部分脚本依赖旧版可执行程序、原始分发压缩包、原机器的测量环境和外部大文件，这些内容未随仓库发布。旧版界面实验还依赖 Dear ImGui。检查路径、输入和输出目录后再单独使用历史脚本，部分脚本会清理指定工作目录。

仓库内可直接复核的是上述五批 CSV 数据。问卷端到端部分提供脚本与汇总表，未附完整问卷验证压缩档。500 份示例来自固定种子生成器，720 份示例由工作台构建脚本生成。
