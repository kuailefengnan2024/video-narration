# Video Narration

**个人剪辑前的创意旁白助手** — 素材丢进来，自动产出可配音的旁白草案；剪辑时打开 `outputs/narration/` 挑选、改写即可。

配置**只维护 `prompts/` 下的提示词文档**，通过 `{{include:xxx}}` 互相引用组合。

## 提示词体系

```mermaid
flowchart TB
    BG[background.txt] --> U[user.txt 初稿]
    ST[style.txt] --> U
    U --> DRAFT[初稿 .draft.txt]
    BG --> P[polish.txt 打磨]
    ST --> P
    DRAFT --> P
    P --> FINAL[成稿 .txt]
    F[视频关键帧] --> U
    F --> P
```

| 文件 | 职责 | 你要改什么 |
|------|------|------------|
| `background.txt` | **当前视频 case 的背景** | **每换一批素材改一次** |
| `style.txt` | 文案风格标准 | 调风格时改 |
| `user.txt` | 初稿入口 | 一般不用常改 |
| `polish.txt` | **二轮打磨**：对照标准 + 初稿压到极致 | 想改打磨策略时动它 |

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
2. 把视频放进 `inputs/video/`，或在 `run.py` 改 `VIDEO_DIR` 指向任意文件夹
3. `python run.py`（并行处理该目录下全部视频）

### run.py 前置参数

```python
VIDEO_DIR = r"inputs/video"                  # 视频文件夹
MAX_WORKERS = 1                              # 视频级并发（长视频建议 1）
FRAME_WORKERS = 8                            # 帧级并发（完成一帧立刻写入文件）
ENABLE_POLISH = True                         # 打磨开关
POLISH_ROUNDS = 2                            # 每帧润色遍数
MODEL = "doubao-seed-2-1-pro-260628"
PROMPT = "user"
```

流水线：抽帧 → 初稿（`*.draft.txt`）→ 打磨第1遍（`*.p1.txt`）→ … → 最后一遍（`*.txt`）。  
每完成一帧立刻写入对应文件。帧级并行；单帧失败跳过不拖垮整批。有效 API 并发 ≈ `MAX_WORKERS × FRAME_WORKERS`。

`.env` 只放密钥（`ARK_API_KEY`），不放模型选择。

环境变量：

| 变量 | 说明 |
|------|------|
| `ARK_API_KEY` | 火山方舟 API 密钥（写在 `.env`） |

## 抽帧与送图

**送图方式**：每张关键帧单独一次 VLM 请求；帧级并行（`FRAME_WORKERS`）；**每完成一帧立刻写入** `*.draft.txt` / `*.txt`（按画面序号排列，可边跑边打开看）。

| 视频时长 | 帧数 | 采样逻辑 |
|----------|------|----------|
| < 10s | **1** | 仅抽正中一帧 |
| 10s ~ 1min | 1 → 5 | 锚点间线性插值 |
| 1 ~ 3min | 5 → 7 | 锚点间线性插值 |
| 3 ~ 10min | 7 → 9 | 锚点间线性插值 |
| > 10min | `9 + (t-600)/seconds_per_frame` | **无硬封顶**（仅受 `min_gap_sec` 约束） |

例：73 分钟、`seconds_per_frame=90` → 约 **51 帧**（初稿 51 次 + 打磨 51 次 API）。

**位置策略**：单帧取 `时长 / 2`；多帧时首/尾锚定 margin 外，中间均匀插值。

**调参**：`run.py` 的 `SAMPLING.seconds_per_frame`；排查看 `outputs/frames/*/sampling.json`。

```text
画面覆盖不够 → 减小 seconds_per_frame（如 60）
嫌慢/贵      → 增大 seconds_per_frame（如 180）
```

## 踩坑记录

| 现象 | 解法 |
|------|------|
| 风格不对 | 改 `style.txt` |
| 输出格式想变 | 改 `user.txt` 中的输出格式段 |
| 旁白和画面不贴 | 减小 `seconds_per_frame`；查看 `outputs/frames/*/sampling.json` 确认采到关键段落 |
| 抽帧失败 | 确认 ffmpeg 在 PATH；看报错时间戳是否超出片长 |
