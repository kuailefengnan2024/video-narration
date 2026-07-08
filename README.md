# Video Narration

**个人剪辑前的创意旁白助手** — 素材丢进来，自动产出可配音的旁白草案；剪辑时打开 `outputs/narration/` 挑选、改写即可。

配置**只维护 `prompts/` 下的提示词文档**，通过 `{{include:xxx}}` 互相引用组合。

## 提示词体系

```mermaid
flowchart TB
    BG[background.txt] --> U[user.txt 入口]
    ST[style.txt] --> U
    U --> LLM
    F[视频关键帧] --> LLM
```

| 文件 | 职责 | 你要改什么 |
|------|------|------------|
| `background.txt` | **当前视频 case 的背景**（如：济州岛旅游 vlog） | **每换一批素材改一次** |
| `style.txt` | 文案风格：三层思路、幽默基调、约束 | 调风格时改 |
| `user.txt` | 入口：角色设定 + 组装背景/风格 + 输出格式 | 一般不用常改 |

## 目录结构

```text
video-narration/
├── inputs/video/
├── outputs/narration/
├── prompts/
│   ├── background.txt
│   ├── style.txt
│   └── user.txt
├── run.py
└── requirements.txt
```

## 快速开始

```bash
pip install -r requirements.txt -i https://bytedpypi.byted.org/simple
```

1. 编辑 `prompts/background.txt`（本片背景）和 `prompts/style.txt`
2. 在 `run.py` 顶部填写 `VIDEO_PATH`（单个）或 `VIDEO_DIR`（批量）
3. `python run.py`

### run.py 视频输入参数

```python
MODE = "single"                              # single | batch
VIDEO_PATH = r"inputs/video/jeju_day1.mp4"   # 单个视频（绝对/相对路径均可）
VIDEO_DIR = r"D:\素材\待处理"                 # 批量目录；留空则用 inputs/video/
```

环境变量：

| 变量 | 说明 |
|------|------|
| `APICORE_API_KEY` | API 密钥 |
| `APICORE_BASE_URL` | API 入口 |
| `APICORE_MODEL` | 视觉模型，**Doubao 2.1**（填控制台 endpoint ID） |

## 抽帧策略（Doubao 2.1）

帧数已针对 Doubao 2.1 压低，减少 vision token 消耗。

| 视频时长 | 送 VLM 帧数 | 采样逻辑 |
|----------|------------|----------|
| ≤ 15s | 3（`min_frames`） | 固定最少，覆盖头中尾 |
| 15s ~ 1min | 3 → 5 | 锚点间线性插值 |
| 1 ~ 3min | 5 → 7 | 锚点间线性插值 |
| 3 ~ 10min | 7 → 9 | 锚点间线性插值 |
| > 10min | 10（`max_frames`） | 封顶 |

**位置策略**：首帧 / 尾帧锚定在片头片尾 margin 之外，中间均匀插值；相邻帧至少间隔 0.4s。

**调参**：`run.py` 的 `SAMPLING`；排查看 `outputs/frames/*/sampling.json`。

```text
画面覆盖不够 → 略增 max_frames（如 12）
仍嫌慢/贵    → 保持默认或再降 min_frames=2
```

## 踩坑记录

| 现象 | 解法 |
|------|------|
| 风格不对 | 改 `style.txt` |
| 输出格式想变 | 改 `user.txt` 中的输出格式段 |
| 旁白和画面不贴 | 增大 `max_frames`；查看 `outputs/frames/*/sampling.json` 确认采到关键段落 |
| 抽帧失败 | 确认 ffmpeg 在 PATH；看报错时间戳是否超出片长 |
