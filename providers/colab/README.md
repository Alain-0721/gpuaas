# Google Colab

在 Colab 上跑 [无审查大模型服务](../../workloads/llm-uncensored)。

## 快速开始

1. 打开 `notebook/无审查写小说+生图双专线（云盘免重下）.ipynb`，右上角运行时类型选 GPU，档位见下表。
2. 点左上角 **▷ 全部运行**。
3. 第 1 步会挂载 Google Drive：模型缓存到 `MyDrive/colab_ollama_models`，密钥和 endpoint 写到 `MyDrive/colab_dsh_bridge`（`secret.key` / `endpoint.json`），首次拉取后重开免重下。
4. 第 3 步输出本次的公网地址（默认临时 `https://xxxx.trycloudflare.com`），复制下来。
5. 在 Windows 本机上双击 `scripts/Colab.bat`，粘贴第 3 步的地址（也可以直接把地址当参数传给 bat），脚本会更新本机 dsh 配置并做 `/health` 自检。

## 费用与抢卡

- Google AI Pro 每月送 200 Colab 单元；L4 约 2.7 单元/小时（以 notebook 标注为准，实际以 Colab 计费为准）。
- 抢不到 L4 时常见原因是当时没货（503）或已占一台再要（412）；额度被限的提示是 “You cannot currently connect to a GPU due to usage limits”，需等 1–5 天。

## 模型与显卡档位

默认模型：`huihui_ai/Qwen3.8-abliterated`（L4 主力）。

| 档位 | 显存 | 全能首选 | 备选 |
| --- | --- | --- | --- |
| L4 | 22.5 GB | `huihui_ai/Qwen3.8-abliterated` | `huihui_ai/gemma-4-abliterated:26b`；纯小说 `hf.co/DavidAU/Qwen3.6-27B-Fable-Fusion-711-Uncensored-Heretic-NM-DAU-NEO-MAX-MTP-GGUF:Q4_K_M` |
| A100-40G（不勾高 RAM） | 40 GB | `huihui_ai/Qwen3.8-abliterated:27b-q5_K_L` | `huihui_ai/gemma-4-abliterated:31b`；纯小说 `hf.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF:Q8_0` |
| A100-80G（勾高 RAM） | 80 GB | `huihui_ai/qwen3.5-abliterated:35b` | `hf.co/huihui-ai/Huihui-Qwen3.5-122B-A10B-abliterated-GGUF:Q3_K_M`；`hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:IQ4_XS` |
| G4-96G | 96 GB | `huihui_ai/qwen3.5-abliterated:122b` | `hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:Q4_K_M` |

上下文窗口按显存自动定：≥38 GB 为 65536，L4 档 40960 / 57344（按模型），更小为 16384。

## 本机同步脚本

- `scripts/sync_colab_url.py`：把 Colab 新网址写入 `~/.dsh/profiles/desktop/cordis.patch.yml`，`colab-uncensored` → `<新地址>/rp/v1`，`colab-agent` → `<新地址>/agent/v1`，然后对 `<新地址>/health` 自检。
- `scripts/Colab.bat`：本机双击入口，调用 `sync_colab_url.py`。

## 注意

- Colab 会话断线、被回收后需要重抢 GPU、重新全部运行，再双击 bat 同步新地址。
- 密钥与 endpoint 只存在你的 Google Drive 里，**不要**提交进仓库。
