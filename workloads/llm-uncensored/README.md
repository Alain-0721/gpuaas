# 无审查大模型：写小说 + 生图

单卡跑一个无审查（abliterated / uncensored）大模型，通过 FastAPI 网关同时提供两条 OpenAI 兼容专线。

## 接口

| 路由 | 用途 | 特点 |
| --- | --- | --- |
| `/rp/v1` | 写小说 / 纯文笔 RP | 剥离 `tools` / `tool_choice`，强制长输出、关闭思考模式；`max_tokens` 至少 16384；默认 temperature 0.85、frequency_penalty 0.15 |
| `/agent/v1` | 生图 / Agent（调 ComfyUI + 看图） | 保留工具调用，单次输出最多 4096 tokens；默认轻度思考 |
| `/v1` | 默认 | 走 Agent 模式 |

鉴权：`Authorization: Bearer <API Key>`，Key 由各提供商 notebook 第一步生成或复用。

网关还会做：`developer` → `system` 角色归一化、`max_completion_tokens` → `max_tokens` 归一化、大图 base64 压缩到 1024px（小图原样返回）、模型不支持工具时自动剥离工具重试一次。

## 模型

默认按提供商的显卡档位选，详见各提供商 README。

- L4 / R9700 轻量档：`huihui_ai/Qwen3.8-abliterated`、`huihui_ai/gemma-4-abliterated:26b`
- A100-40G / W7900D 主力档：`huihui_ai/Qwen3.8-abliterated:27b-q5_K_L`、`huihui_ai/gemma-4-abliterated:31b`
- A100-80G / G4 大档：`huihui_ai/qwen3.5-abliterated:35b`、`huihui_ai/qwen3.5-abliterated:122b` 等

引擎：Ollama，FlashAttention + q8_0 KV 缓存，单路独占，`keep_alive` 24h。

## 已落地

- Colab：`providers/colab/notebook/无审查写小说+生图双专线（云盘免重下）.ipynb`
- AMD Radeon Cloud：`providers/amd-radeon-cloud/notebook/AMD_Radeon_Cloud_无审查双专线_ROCm.ipynb`

## 注意

- 模型是无审查版本，请自行承担使用责任，不要用来生成违法或侵权内容。
- 本仓库只放部署本子和同步脚本，不含模型权重和密钥。
