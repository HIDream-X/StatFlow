# StatFlow 4.1 · 源码与复核

保持压缩包内的目录层次。Windows x64，Python 3.13，Node 24。工程无在线前端依赖。WebView2 内嵌模式依赖系统运行时，独立 HTML 使用现代浏览器。

## 源码结构

- app.js、session.js 与 Save.cs 管理菜单、版本、存储与帮助。workbench.js 负责三个工作区、变量列表、数据处理和结果管理。grid.js、editor.js 和 filters.js 负责表格及筛选，survey.js 和 teaReport.js 对接问卷。
- analysis.js、math.js、models.js 负责本地统计计算。graphics.js 和 diagnostics.js 生成 SVG 及诊断图。ooxml.js 组织 Word 和 Excel 包。
- io.js、lab.js 与 Host.cs 对接本地文件和独立读取进程。reader.cpp 复用 core/src 的 ICsvRecordReader 及三种 C++ 路径，另有三种 Python 工作进程路径。Python 依赖只供 D–F 读取方案使用。
- src/ui.py 读取历史封存记录并生成 HTML。P4 中 C 在 8 组场景中 6 次最快，B 有 2 次。默认采用多数场景较快的 C。未拟合未经验证的文件体积分界点。仅桌面内嵌模式可经 WebView2 请求本地核心。HTML 单独打开以 JavaScript 解析文件。
- 临时 CSV 写入系统临时目录的随机子目录。正常读取完成后清理。进程异常退出时请检查残留。项目保存为本地 JSON，包含原始记录。

## 重建

在源码包根目录执行以下命令。仅更新网页可只执行第一条。前端依赖的演示 CSV 和历史汇总已包含在源码包。Windows 发布包包含已构建的六种读取器及其依赖。将解压后的运行包复制到 app/dist 可复用二进制依赖并单独重建宿主。

```powershell
python app/src/ui.py
python app/src/host_build.py
python -X utf8 app/tests/desktop_test.py --compat
node app/tests/check.cjs
python -X utf8 app/tests/stats.py
python -X utf8 app/tests/check.py
node app/tests/office.cjs
python app/tests/office.py
python -X utf8 app/tests/desktop_test.py
python -X utf8 app/src/setup.py
python app/src/package.py app source
```

独立核对使用 NumPy、pandas、SciPy、statsmodels、scikit-learn、openpyxl、Pillow、python-docx。--compat 验证独立读取、项目落盘与覆盖，不依赖网页渲染。无参数桌面验证以诊断文本中的 PASS 为准，进程正常退出本身不算通过。

从头编译读取器需要 CMake、Ninja、MinGW-w64 g++，运行 src/build_core.py。完整重建依赖还需要设置 WEBVIEW2_SDK 指向系统 SDK DLL 目录，STATFLOW_CONDA 指向与 portable.py 清单一致的本地 Python 3.14 与 pandas 环境，然后运行 desktop.py 和 portable.py。历史独立实验程序保留在原项目，发行包内没有现场评测入口。

## 4.0 发布复核

inference.js 实现新增统计量与模型结果回写，pro.js 管理单表导出、缺失筛选、变量管理与项目检查，studio.js 提供科研绘图设置。StatFlow.ico 已包含在源码中，若需重新生成，使用装有 Pillow 的 Python 运行 src/icon.py。安装器由 src/setup.py 生成，随程序一起解压后运行。每次修改分发内容都需先更新安装清单，再执行 package.py。Setup.exe --check-bundle 检查当前分发目录，Setup.exe --verify-copy 将指定文件复制到新的临时目录并逐个校验，完成后移除测试副本。两种验证模式均不写桌面快捷方式。

自动测试统计脚本依赖 tests/check.cjs 生成的 results.json、audit.json 与 four.json。tests/desktop_test.py --compat 生成独立导入项目便于前端读回复核。首次运行不带 --compat 的测试请关闭未保存的测试窗口。若 WebView2 环境不支持渲染，保留失败记录并在目标电脑单独验证。


工作表、筛选方案与合并逻辑位于 book.js，量表与复核在 research.js。advanced.js 提供新增检验和回归模型。绘图配置由 design.js、plotui.js 管理，explore.js 负责记录映射、箱线图和相关矩阵，publication.js 负责 TIFF 字节编码和系列颜色。四版专项测试见 tests/four.cjs。解压后如需复核两个归档文件，将它们放在 app 目录内，在该目录执行 python -X utf8 verify_release.py。

## 4.1 工作表与绘图交互

src/sheets.js 处理工作表菜单和排序。src/layers.js 按变量角色建立子图、配置样式并排列导出画布。src/combined.js 负责同图比较。src/explore.js 负责异常点、箱线图和原始行列定位。src/plotui.js 管理撤销和重做。

tests/check.cjs 自动执行 tests/interaction.cjs 并生成 tests/plots41.json，其中含用于离屏检查的 SVG。模拟控件测试不覆盖 Windows 上的真实鼠标事件、字体、剪贴板或本机文件对话框。

## 使用说明

手册正文维护在 app/dist/使用说明.md。src/guide.py 在构建时读取 UTF-8 Markdown，按二级标题生成目录，按三级标题组织可搜索的操作说明。正文支持段落、单层列表、引用、行内代码、加粗和简单表格。src/guide.js 和 src/guide.css 负责菜单内的显示、搜索和 Markdown 保存。

修改说明后重新执行 src/ui.py 和 src/setup.py，再运行 src/package.py app source。带手册的归档名以 -Guide.zip 结尾，保留上一次发布的文件。tests/help.cjs 核对内置与独立说明的一致性、查询结果、项目状态和快速上手中的示例人数。
