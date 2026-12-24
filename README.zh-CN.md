# SpikeLedger 使用说明

[English](README.md) · [方法与文件格式](docs/method.md) · [验证范围](docs/verification.md)

SpikeLedger 用于科研中的 SEEG 棘波候选检测、逐触点波峰复核和结果核对。合成示例可以离线体验。

**[在浏览器中体验波峰复核](https://hengxing-op.github.io/SpikeLedger/)** · 6 个触点、12 个模拟事件 · 无需安装

## Windows 免安装版

**[下载 Windows x64 完整版](https://github.com/hengxing-op/SpikeLedger/releases/download/v0.1.0/SpikeLedger-0.1.0-Windows-x64.zip)** · [全部发布文件和校验值](https://github.com/hengxing-op/SpikeLedger/releases)

1. 将压缩包完整解压到较短的本地路径，双击 **SpikeLedger.exe**。保留同目录下的 `runtime`、`model` 和 `examples` 文件夹。程序尚未数字签名，使用前请对照 `SHA256SUMS.txt` 核对压缩包。
2. 点击右上角“中文”，选择“载入示例数据” → “开始”，然后选择结果存放位置。程序内置 Python 和 AiED 原版 CNN，默认用 CPU 离线运行，无需另外下载权重或安装显卡驱动。
3. 如果只想练习波峰复核，点击“复核示例（不用 CNN）”。如果已有研究人员发来的复核网页，直接用浏览器打开即可。

## 先用示例练习

1. 解压后双击 [examples/demo/review-001.html](examples/demo/review-001.html)，在 Chrome 或 Edge 打开。复核网页和桌面程序每次打开时都默认使用英文。点击“中文”可切换当前窗口的语言。示例有 6 个触点、12 个模拟事件，无需安装 Python。
2. 试着调整第一条事件的 A2。绿点代表原建议峰，红点代表人工修改。单击会在附近找峰，按住 Shift 点击则取指定采样点。右键移除峰。撤销只作用于当前事件，若已自动跳转，请先返回原事件。
3. 按 1 通过、2 不通过、3 不确定。左右方向键只翻页。每屏最多 9 个触点，用滚轮或上下方向键切换。将鼠标放在波形区，按空格加滚轮可调整增益。整事件通过时，改一个峰后其他建议峰会保留。灰色通道仅供观察，未审的峰不会进入确认结果。
4. 离开前点击“导出标注 CSV”，确认下载完成。下次打开同一份网页，点击“载入标注 CSV 续做”。网页不会自动保存进度。
5. 示例的结果应与原来的 examples/demo 文件夹配对。请保留整套目录。不要用另一次运行生成的新目录代替。

## 从源码安装

使用 Windows 免安装版或只负责复核的人可以跳过本节。源码安装建议使用 Python 3.10–3.13 独立环境。进入源码目录后运行以下命令。

```sh
python -m pip install .
python -m spikeledger gui
```

Windows 已具备 Python 和依赖时也可双击 Launch-Windows.cmd。医生单独复核时只需要对应的 HTML。

如果想从原始信号开始体验，可在源码目录运行下面的命令。第一行生成合成数据，第二行自动检测，第三行演示导入其他算法的候选并限定复核触点。后两行生成各自的复核目录。

```sh
python examples/make_inputs.py example-input
python -m spikeledger detect example-input/traces.csv --fs 1000 -o template-run
python -m spikeledger detect example-input/traces.csv --fs 1000 --peaks example-input/peaks.csv --targets A1,A2 -o import-run
```

- 在“检测”页选 EDF 或 CSV。EDF 必须列出已核实的颅内触点，例如 A1,A2,A3，采样率从记录读取。CSV 第一行是触点名，每行是同一时刻各触点的微伏值，另填采样率。
- 原始 EDF 仅支持规定的心电边界布局。对其他设备，请先自行核实通道角色，再导出连续、仅含 SEEG 的信号矩阵。不要直接把头皮与颅内同名通道合并。
- “限定复核触点”留空会复核全事件。填 A1,A2 时，其他触点仍可见，仅 A1 和 A2 的峰可以进入确认结果。
- “外部候选”可使用其他算法输出的 CSV，按 channel,sample 的顺序排列。sample 从原始文件的第 0 个采样点开始计数。导入模式直接使用原始电压和外部峰位，不运行模板或 CNN。
- 长记录建议先选一段，起点包含、终点不含。上面的合成示例长 32 秒，采样率为 1,000 Hz。输入 10000 和 30000 时，读取第 10 秒至第 30 秒之前的信号。导出仍用源文件采样点。若使用外部候选，请仅提供这段范围内的行。
- 选择存放位置后会新建目录。发给获授权的复核者时，长记录可能有多页，请逐页处理。完成后在“汇总复核”页选择原目录和每页的一份结果。勾选“保留未完成事件”才允许部分汇总。

## 如何理解结果

- candidates.csv 记录所有候选。review-001.html 等网页内嵌真实或模拟的波形。manifest.json 和 source-map.json 用来定位原数据。
- events.csv 每个事件一行。audit.csv 区分原建议、修改、删除和未审。confirmed.csv 只收录已通过且在复核范围内的峰。
- 横轴以秒为单位，零点是第一个建议峰。橙色、红色虚线分别标示前后 50 和 100 ms。左侧按毫秒显示各峰相对时间。结果表中的 sample 和 seconds 对应原文件的起始位置。
- 图中幅值是该点相对零点前 150 至 50 ms 平均电压的绝对差。该区间不足时改用完整片段均值。悬停时显示该采样点的电压。调整窗口和增益只改变显示。
- 复核只需要波形和候选峰。旧表自带的研究标签只保留在分析端。旧回执须配对原复核目录。
- 默认沿用输入参考。平均参考可能在别的触点引入同步响应，候选触点数不能当作独立事件数。波峰时差不能直接证明传播方向。

## 数据与使用范围

本软件仅供科研。验证使用合成信号，不提供患者数据，也没有据此估算临床准确率。真实波形网页同样含敏感信息，仅在获授权环境处理。不要将其、回执、映射表、截图或记录文件上传公开平台。

Windows 免安装版包含 [AiED 原版权重和第三方声明](portable/NOTICES.txt)。源码包和 Python 安装包不含权重，在这两个版本中启用 CNN 需要另取 [AiED 指定模型](https://github.com/ecoglab/aied/tree/cfa17cc656bc2b12214285d26aaa53488bbc72de)。请查阅[方法说明](docs/method.md)及[上游版权声明](src/spikeledger/THIRD_PARTY.txt)。
