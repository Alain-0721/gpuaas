# 通用架构

所有提供商 + 服务都走同一条链路，区别只在“实例怎么来”和“模型存在哪”。

```
云 GPU 实例（Colab / AMD Radeon Cloud / …）
  └─ 推理引擎（现在是 Ollama，未来按服务换 vLLM / SGLang / ComfyUI 等）
       └─ FastAPI 双专线网关（127.0.0.1:8000）
            ├─ /rp/v1     写小说 / 纯文笔专线
            ├─ /agent/v1  生图 / Agent 专线
            └─ /v1        默认，走 Agent 模式
                 └─ Cloudflare 隧道（临时 trycloudflare.com，或固定域名 Token）
                      └─ 本机客户端（dsh 等），按专线 baseURL 调用
```

## 各环节说明

### 1. 云 GPU 实例

- 提供商决定积分/计费、显卡型号、持久化方式、网络（见 `providers/README.md`）。
- 实例到期/销毁后，临时工作区一般会清空；模型缓存和密钥能不能活下来，取决于提供商有没有持久化挂载（Colab 靠 Google Drive，AMD 靠启动时选持久化 `/workspace`）。

### 2. 推理引擎

- 现在的无审查大模型服务用 Ollama：拉模型、常驻显存、提供 OpenAI 兼容的 `/v1` 接口。
- 换服务时引擎跟着换（例如视频服务大概率不用 Ollama），但网关对外暴露的 OpenAI 兼容接口形状尽量保持一致。

### 3. 双专线网关

- 一个 FastAPI 应用，同时挂两条路由，鉴权都是 `Authorization: Bearer <API Key>`。
- `/rp/v1`：剥离 `tools` / `tool_choice`，强制长输出、关闭思考模式，专心写文。
- `/agent/v1`：保留工具调用，控制单次输出长度，用于调 ComfyUI 等工具 + 看图。
- 网关还会做：`developer` → `system` 角色归一化、`max_completion_tokens` → `max_tokens` 归一化、大图 base64 压缩到 1024px、模型不支持工具时自动剥离工具重试一次。
- API Key 由 notebook 第一步生成或复用，存在提供商的桥接目录（`secret.key`），**不要打印、不要提交**。

### 4. 公网隧道

- 默认用 Cloudflare 临时隧道，每次启动地址都会变，启动后要把新地址同步到本机配置。
- 想固定地址，在 notebook 第一步填 `CF_TUNNEL_TOKEN`（Cloudflare Zero Trust），用绑定的固定域名。

### 5. 本机同步

- 每次实例重启、地址变化后，在本机更新各专线的 `baseURL`（Colab 版是双击 `sync_colab_url.py` / `Colab.bat`，AMD 版是直接复制 endpoint 里的地址）。
- 同步后对 `/health` 做一次连通自检，通过再用。
