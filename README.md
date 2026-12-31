# bszzz · Telemetry V2 Neon

把 GoPro 卡丁车原片的车速、平面载荷和过去 5 秒的变化放进右下角。只需文件和起止时间，整段按原帧率更新，左下角留给 [Broadcast V4 计时器](https://github.com/Boooshen/bszzz-karting)。

![右下角仪表，合成数据示意](preview.png)

预览下方的色带仅用于说明。0.5 G 为浅蓝，0.8 G 为冰蓝，1.0 G 起蓝色更浓。1.5 G 以上保持最高饱和度，读数继续变化。成片只改变 G AVG 数字的颜色。

## 下次直接说

> 读取 Boooshen/bszzz-telemetry 的 PROMPT.md，用 Neon V2 处理这段 GoPro 原片的 00:10–00:40。保持原画幅、帧率和现场声，只交付右下角带仪表的 MP4。

示例时间为虚构区间，使用时请替换为本次起止时间。预览图由数学函数生成，未使用车载画面、真实车速、G 值或定位记录。

[制作指令](PROMPT.md) · [示例配置](example.json) · [样式与算法](DESIGN.md) · [BZ 矢量标志](assets/bszzz-bz.svg)

## 隐私与本地文件

- 原片、成片、截图、录音和传感器数据只在本机处理。建议把它们放在仓库目录之外。
- 调整默认值时，把 `example.json` 复制成 `local.json`，运行时使用 `--config local.json`。请保留公开的 `example.json` 和 `preview.png` 作为虚构示例。
- `.gitignore` 默认只放行模板源码、文档和指定素材。Git 仍会跟踪已收录文件的修改，网页上传也不受这条规则保护。发布前请检查文件列表和提交署名。

## 本地运行

使用 Python 3.10+，确保终端可以运行 ffmpeg 和 ffprobe。默认使用带 libx264 的 FFmpeg。下载整个仓库并进入目录，或在 GitHub 上点击 **Use this template** 创建自己的副本。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest -v
python3 render.py "input.MP4" "lap.mp4" --start 00:10 --end 00:40
```

- 时间相对原片开头，支持秒、MM:SS、HH:MM:SS 和小数秒。输出文件名必须未被占用。
- 想先看仪表可以使用下方第一条命令。第二条读取同一个 JSON 输出视频。命令行的起止时间优先于配置文件。
- 适合固定帧率、横向、无旋转标记的 SDR BT.709 GoPro 原片。已验证 GPS9 + ACCL 数据读取。GPS5 + GPSF 有兼容路径，其他机型需核实数据与时序。
- 只处理指定区间。不会自动找最快圈，也不会将计时器或配乐加入视频。音频取第一条音轨重新编码为 AAC，保留现场内容。

```bash
python3 render.py "input.MP4" "check.png" --config example.json --preview --preview-at 00:20
python3 render.py "input.MP4" "lap.mp4" --config example.json
```

Apple Silicon 可加 `--encoder hevc_videotoolbox` 使用本机 HEVC 编码器。若硬件不可用，改用默认的 `libx264`。

## 与计时器搭配

默认顶栏显示 **KM/H** 和 **G AVG**。车速用白色，G 值随载荷从浅灰蓝连续加深到饱和蓝，5 秒曲线固定为冰蓝色（`#70D6FF`），G-G 图保留荧光黄光点。紫色和绿色留给计时器的成绩提示。两侧面板均按 372×128、12 像素圆角、左右镜像边距和相同基线缩放。姓名和 BZ 只在左下角的计时器出现。

1. 先用本模板读取 GoPro 原片，按所选时段生成 `lap.mp4`。保持 `show_driver` 为 `false`。
2. 按 [计时器说明](https://github.com/Boooshen/bszzz-karting/blob/main/PROMPT.md) 从 `lap.mp4` 的第 0 帧重新标定四个计时点，再叠加计时器。

单独使用遥测并希望恢复署名时，加 `--show-driver --driver bszzz`，或在本机配置中设置 `"show_driver": true` 和 `"driver": "bszzz"`。旧配置里只写昵称不会显示署名。

## 从 Mac 读取相机

GoPro 使用 MTP 时可能不会作为磁盘显示。可用 macOS「图像捕捉」导入，或使用随附的可选工具。先接好相机、开机，确保只有一台 GoPro 连接。需要 Xcode Command Line Tools。

```bash
clang -fobjc-arc -framework Foundation -framework ImageCaptureCore camera.m -o camera
./camera
./camera GX010001.MP4
```

不带参数只列出文件，最后一条要换成相机上的实际文件名。工具只复制同名的单个 MP4 到当前目录，不删除相机文件。若连接权限受限，用图像捕捉或读卡器导入即可。不要先通过剪辑软件转码，转码可能丢失 gpmd 轨。

## 数据边界

- G AVG 是根据水平轨迹和速度估算的短时平均载荷。红绿灯、坑洼和机位摆动等造成的垂直冲击不在读数内，读数也不代表人体实测。
- 脚本检查定位覆盖、断点和速度一致性。定位不足时请换用带有效 GPS 的原片。极短片段、静止和低速漂移可能使方向估计不可靠。
- 输出只映射画面与首条音轨，不打包原始 GPS。原片、定位、私人配置和成片请放在本地。发布前仍需自行检查画面和声音。

## 文件与来源

`gpmf.py` 读取传感器，`signals.py` 对时和平滑，`hud.py` 绘制图层，`render.py` 合成视频。预览可用 `python3 -c "import test_template as t; t.preview('preview.png')"` 重建。

使用 [bszzz-karting](https://github.com/Boooshen/bszzz-karting) 的计时数字和 BZ 视觉体系。Montserrat Bold 附 [SIL OFL](assets/OFL.txt)。格式参考 [GoPro GPMF](https://github.com/gopro/gpmf-parser)，车载转播设计灵感亦来自 [GuoKui 的计时模板](https://github.com/guokui12/f1-style-pole-lap-template-4-agents)。
