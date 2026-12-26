# StatFlow

**离线统计分析软件 · 4.1**　｜　2026 年秋季 C++ 课程项目

[软件使用说明](app/dist/使用说明.md) · [构建与测试](app/BUILD.md) · [实验复核指南](EXPERIMENTS.md) · [验证记录](app/dist/验证记录.md)

StatFlow 将问卷整理、统计分析和科研绘图放在同一个本地工作区。筛选一次样本，分析和绘图会沿用同一范围。点击箱线图中的异常点，还能回到原始答卷核对。

项目从一个问题开始。**读取同一份 CSV，C++ 究竟比 Python 快多少？** 为了让比较具有可重复性，我们统一了六种读取方案的输入、计时与结果校验。沿着数据从文件进入内存、再进入统计分析的路径，项目逐步发展成今天的 StatFlow。

## 选择入口

| 目标 | 从哪里开始 |
| --- | --- |
| 体验软件 | 按下方步骤生成离线工作台，打开内置模拟问卷 |
| 查阅某个功能 | [使用说明](app/dist/使用说明.md) 或软件右上角菜单中的「使用说明」 |
| 检查性能结论 | [实验复核指南](EXPERIMENTS.md) 和 [原始运行记录](experiments/results/) |
| 阅读 C++ 实现 | [基准测试](benchmark/src/core/) · [数据读取与分析](core/src/) · [桌面读取器](app/src/reader.cpp) |
| 修改界面或统计功能 | [应用源码](app/src/) 和 [回归测试](app/tests/) |

## 快速体验

在有 Python 3.13 的 Windows 电脑上，从仓库根目录执行以下 PowerShell 命令。生成工作台只需要 Python 标准库。

~~~powershell
python -X utf8 app/src/ui.py
Start-Process -FilePath .\app\dist\StatFlow.html
~~~

1. 选择「使用示例数据 → AI 付费意愿 · 720 份」。
2. 在表头只保留年级为大一、性别为女的记录，顶部应显示 **101 / 720**。
3. 打开「统计分析 → 描述性分析 → 频数与多选」，选择「是否会员」。编码 1 和 0 分别有 55 份和 46 份。
4. 进入「科研绘图」，用频数条形图查看同一批记录。清除筛选后可重新分析全部 720 份问卷。

浏览器版本在本地运行，使用 JavaScript 解析数据。Windows 桌面版通过 C# 和 WebView2 加载相同的界面，并可调用本机 C++ 与 Python 读取器。完整桌面构建还需要编译器、WebView2 SDK 和 Python 运行环境，详见[构建说明](app/BUILD.md)。

## 从数据到图表

| 工作区 | 可以完成的操作 | 代码入口 |
| --- | --- | --- |
| 数据工作台 | 多表管理、表头筛选、缺失处理、反向计分、问卷复核 | [表格](app/src/grid.js) · [筛选](app/src/filters.js) · [量表](app/src/research.js) |
| 统计分析 | 描述统计、信效度分析、组间比较、相关、回归与聚类 | [基础分析](app/src/analysis.js) · [统计模型](app/src/models.js) · [进阶方法](app/src/advanced.js) |
| 科研绘图 | 28 种图形、同图比较、分面、异常点定位和图片导出 | [绘图](app/src/graphics.js) · [布局](app/src/layers.js) · [交互](app/src/explore.js) |

仓库保留当前 4.1 版的应用代码。早期实验程序和验证脚本用于说明研究过程，阶段编号沿用实验记录中的命名。

## 性能研究

在问卷端到端验证的 8 组指定场景中，C 方案在 6 组取得最短中位用时，B 方案在另外 2 组领先。这个结果受数据分布、实现和测试环境影响，不能据此给出两种语言之间固定的速度倍数。可直接查看[问卷任务对照表](experiments/stage6/03_产品任务表_草稿.csv)。

另有 5 个 CSV 基准与补充实验批次，共 868 条运行记录。以下命令读取封存结果，检查 564 条有效正式记录对应的 96 组读取时间中位数，不需要重新生成大文件。

~~~powershell
python -X utf8 experiments/verify_results.py
~~~

## 测试与边界

生成工作台后，使用 Node.js 24 运行交互、计算和绘图测试。独立统计复算需要额外科学计算依赖，安装说明见 [BUILD.md](app/BUILD.md)。

~~~powershell
node app/tests/check.cjs
python -X utf8 app/tests/stats.py
~~~

自动测试使用模拟控件，未覆盖所有 Windows 桌面环境中的实际点击、显示缩放和剪贴板行为。用于演示的问卷是模拟数据。仓库不包含私人问卷、用户项目、完整 Python 运行环境或旧版软件安装包。

第三方代码随附原许可文件，见 [csv-parser](third_party/csv-parser/LICENSE) 和 [fast_float](third_party/csv-parser/third_party/fast_float/)。
