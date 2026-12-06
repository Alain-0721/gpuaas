# Colab 无审查部署：写小说 RP + 生图双专线

用 Google AI Pro 送的 Colab 积分，在 Colab 上跑无审查模型（Ollama + FastAPI 网关），一次启动同时提供两条专线，本机通过 dsh 调用。

- 🎭 **文笔 / RP 专线**：`/rp/v1` —— 纯文笔小说，不带工具调用，`max_tokens` 至少 16384
- 🎨 **生图 / Agent 专线**：`/agent/v1` —— ComfyUI 工具调用 + 看图审片
- 另有默认路由 `/v1`，走 Agent 模式

## 文件

| 文件 | 说明 |
| --- | --- |
| `notebook/无审查写小说+生图双专线（云盘免重下）.ipynb` | Colab 主本子，全部运行即可，共 4 步：选模型并挂 Drive、启动 Ollama、启动双专线网关、自检 |
| `scripts/sync_colab_url.py` | 本机（Windows）同步脚本：把 Colab 新网址写入 dsh 配置并做 `/health` 自检 |
| `scripts/Colab.bat` | 本机双击入口，调用 `sync_colab_url.py` |

## 快速开始

### 1. 在 Colab 里启动

1. 把 `notebook/` 里的 ipynb 传到 Colab，右上角运行时类型选 GPU，档位见下表。
2. 点左上角 **▷ 全部运行**。
3. 第 1 步会挂载 Google Drive：模型缓存到 `MyDrive/colab_ollama_models`，密钥和 endpoint 写到 `MyDrive/colab_dsh_bridge`（`secret.key` / `endpoint.json`），首次拉取后重开免重下。
4. 第 3 步输出本次的公网地址（默认临时 `https://xxxx.trycloudflare.com`），复制下来。

### 2. 在本机同步新网址

每次 Colab 重启地址都会变，在 Windows 本机上双击 `scripts/Colab.bat`，粘贴第 3 步输出的地址（也可以直接把地址当参数传给 bat）。

脚本会更新 `~/.dsh/profiles/desktop/cordis.patch.yml`：

- `colab-uncensored` 的 `baseURL` → `<新地址>/rp/v1`
- `colab-agent` 的 `baseURL` → `<新地址>/agent/v1`

然后对 `<新地址>/health` 做连通自检，通过后直接在 dsh 里发消息就能用，不用重启、不用改密钥。

## 模型与显卡档位

默认模型：`huihui_ai/Qwen3.8-abliterated`（L4 主力）。

| 档位 | 显存 | 全能首选 | 备选 |
| --- | --- | --- | --- |
| L4 | 22.5 GB | `huihui_ai/Qwen3.8-abliterated` | `huihui_ai/gemma-4-abliterated:26b`；纯小说 `hf.co/DavidAU/Qwen3.6-27B-Fable-Fusion-711-Uncensored-Heretic-NM-DAU-NEO-MAX-MTP-GGUF:Q4_K_M` |
| A100-40G（不勾高 RAM） | 40 GB | `huihui_ai/Qwen3.8-abliterated:27b-q5_K_L` | `huihui_ai/gemma-4-abliterated:31b`；纯小说 `hf.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF:Q8_0` |
| A100-80G（勾高 RAM） | 80 GB | `huihui_ai/qwen3.5-abliterated:35b` | `hf.co/huihui-ai/Huihui-Qwen3.5-122B-A10B-abliterated-GGUF:Q3_K_M`；`hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:IQ4_XS` |
| G4-96G | 96 GB | `huihui_ai/qwen3.5-abliterated:122b` | `hf.co/mradermacher/Behemoth-X-123B-v2.2-i1-GGUF:Q4_K_M` |

上下文窗口按显存自动定：≥38 GB 为 65536，L4 档 40960 / 57344（按模型），更小为 16384。Ollama 开 FlashAttention + q8_0 KV 缓存，单路独占。

## 密钥与隧道

- API Key：本子第 1 步自动生成 `sk-colab-…`，优先读 `colab_dsh_bridge/secret.key`（已配对则复用，本机 dsh 免改密钥），也可以在第 1 步填 `CUSTOM_API_KEY` 指定。
- 公网隧道：默认用临时的 trycloudflare 隧道；想用固定域名，在第 1 步填 `CF_TUNNEL_TOKEN`（Cloudflare Zero Trust Tunnel Token）。
- 注意：`secret.key` 和 `endpoint.json` 只存在你的 Google Drive 里，**不要**提交进仓库，`.gitignore` 已挡掉。

## 花费参考

- L4 约 2.7 Colab 单元/小时（以本子标注为准，实际以 Colab 计费为准）；Google AI Pro 每月送 200 单元。
- 抢不到 L4 时常见原因是当时没货（503）或已占一台再要（412）；额度被限的提示是 “You cannot currently connect to a GPU due to usage limits”，需等 1–5 天。

## 注意

- 模型是无审查（abliterated / uncensored）版本，请自行承担使用责任，不要用来生成违法或侵权内容。
- Colab 会话断线、被回收后需要重抢 GPU、重新全部运行，再双击 bat 同步新地址。
- 本仓库只放部署本子和同步脚本，不含模型权重和密钥。
