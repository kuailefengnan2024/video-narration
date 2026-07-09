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
MAX_WORKERS = 3                              # 并行数
ENABLE_POLISH = True                         # 二轮打磨开关
MODEL = "doubao-seed-2-1-pro-260628"
PROMPT = "user"
```

流水线：抽帧 → 初稿（`*.draft.txt`）→ 打磨（`*.txt`）。  
打磨模块用 `style` + `background` + 初稿再压一轮；单条失败不影响其他。

`.env` 只放密钥（`ARK_API_KEY`），不放模型选择。

环境变量：

| 变量 | 说明 |
|------|------|
| `ARK_API_KEY` | 火山方舟 API 密钥（写在 `.env`） |

## 抽帧策略（Doubao 2.1）

帧数已针对 Doubao 2.1 压低，减少 vision token 消耗。

| 视频时长 | 送 VLM 帧数 | 采样逻辑 |
|----------|------------|----------|
| < 10s | **1** | 仅抽正中一帧 |
| 10s ~ 1min | 1 → 5 | 锚点间线性插值 |
| 1 ~ 3min | 5 → 7 | 锚点间线性插值 |
| 3 ~ 10min | 7 → 9 | 锚点间线性插值 |
| > 10min | 10（`max_frames`） | 封顶 |

**位置策略**：单帧取 `时长 / 2`；多帧时首帧 / 尾帧锚定片头片尾 margin 之外，中间均匀插值。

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
