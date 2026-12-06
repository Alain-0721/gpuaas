# AMD Radeon Cloud

在 AMD Radeon Cloud 上跑 [无审查大模型服务](../../workloads/llm-uncensored)，ROCm 原生适配。

## 快速开始

1. 在 [developer.amd.com.cn](https://developer.amd.com.cn) 注册 AMD AI 开发者计划，用开发者积分兑换算力（新会员默认 100 积分，1 积分兑 1 小时算力，每天最多兑 20 积分），在 Radeon Cloud 控制台兑换后启动实例。
2. 启动时**选持久化 `/workspace`**（不选的话实例销毁后模型和密钥都会清空，下次要重新下载约 20GB 的模型）。
3. 选镜像：Base 镜像以实例里实测为准（文档里 Base 曾标注 ROCm 7.2.1 / PyTorch 2.9.1；ROCm 7.2.4 / PyTorch 2.10.0 是 SGLang / Unsloth / llama.cpp 那几个镜像，不要混淆），在 JupyterLab 里打开 `notebook/AMD_Radeon_Cloud_无审查双专线_ROCm.ipynb`，点 **Run → Run All Cells**。
4. 第 3 步输出本次公网地址（默认临时 trycloudflare.com），把 `rp_base_url` / `agent_base_url` 填到本机客户端；固定域名需求见下。

## 费用与限制

- 一个账号同时只能跑 1 个实例，空闲也扣费，额度用完实例直接删。
- 积分本身不过期，兑成算力券后有效期 30 天（文档另一处写 90 天，两处说法不一，以兑换页为准）。
- 显卡以实例分配为准，常见是 W7900D 48GB / R9700 32GB；Ollama 官方支持这两张卡（gfx1100 / gfx1201），ROCm 7 下原生支持，`HSA_OVERRIDE_GFX_VERSION` 默认留空。

## 模型档位

默认模型：`huihui_ai/Qwen3.8-abliterated:27b-q5_K_L`（W7900D 48GB 主力）。

- W7900D 48GB：`huihui_ai/Qwen3.8-abliterated:27b-q5_K_L`、`huihui_ai/gemma-4-abliterated:31b`、`hf.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF:Q8_0`、`huihui_ai/qwen3.5-abliterated:35b`
- R9700 32GB / 24GB：`huihui_ai/Qwen3.8-abliterated`、`huihui_ai/gemma-4-abliterated:26b`、`hf.co/DavidAU/Qwen3.6-27B-Fable-Fusion-711-Uncensored-Heretic-NM-DAU-NEO-MAX-MTP-GGUF:Q4_K_M`

上下文按显存自动定：≥44 GB 为 65536，30–44 GB 为 40960 / 57344（按模型），更小为 16384。显存偏紧时 notebook 会预警，出现 OOM 先换轻量模型。

## 密钥、隧道与网络

- API Key：notebook 第一步自动生成 `sk-amd-…`，优先复用工作区 `bridge/secret.key`，也可以填固定 `CUSTOM_API_KEY`；默认不在输出里打印明文（`SHOW_API_KEY_IN_OUTPUT = False`）。
- 公网隧道：默认临时 trycloudflare；想固定域名，在第 1 步填 `CF_TUNNEL_TOKEN`。
- 网络：notebook 会自动把 `127.0.0.1/localhost` 排除出平台出口代理，网关用 `trust_env=False`，避免本地请求误走代理。
- `cloudflared` 只从 GitHub 官方源下载，不走第三方代理镜像。

## 注意

- 没有 Google Drive 挂载，模型存在工作区 `dsh_amd_workspace/ollama_models`，持久化与否看启动选择。
- 实例重建后地址会变，按第 3 步的新地址更新本机配置。
