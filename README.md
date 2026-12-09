# gpuass — GPU as a Service 使用方案

把云端 GPU 当成按需的算力服务来用：选一个云 GPU 提供商，跑一个 AI 服务，本机通过统一的网关接口调用。

这个仓库不是某个单一平台的部署脚本合集，而是按**提供商（providers）× 服务（workloads）**两条线组织：

- **providers/**：云 GPU 在哪跑 —— Google Colab、AMD Radeon Cloud，之后还会加
- **workloads/**：云 GPU 上跑什么 —— 现在是无审查大模型（写小说 + 生图），之后会加视频等

同一个服务可以在不同提供商上跑，同一个提供商也可以跑不同服务。新增提供商或服务时，按 `docs/adding-a-provider.md` / `docs/adding-a-workload.md` 的清单来，不要另起一套目录。

## 快速开始

1. 先选服务：现在唯一完整落地的是 [workloads/llm-uncensored](workloads/llm-uncensored)，写小说 RP 专线 `/rp/v1` + 生图 Agent 专线 `/agent/v1`。
2. 再选提供商：
   - 手头有 Google AI Pro 积分、想用 Drive 缓存模型 → [providers/colab](providers/colab)
   - 想用 AMD 的免费算力、跑 W7900D 48GB → [providers/amd-radeon-cloud](providers/amd-radeon-cloud)
   - 对比见 [providers/README.md](providers/README.md)
3. 按对应提供商目录里的 README 跑 notebook，拿到公网地址后同步到本机客户端。

通用架构见 [docs/architecture.md](docs/architecture.md)。

## 目录

```
gpuass/
├── README.md                  # 本文件：总览与选型
├── docs/
│   ├── architecture.md        # 通用架构：实例 → 推理引擎 → 网关 → 隧道 → 本机
│   ├── adding-a-provider.md   # 新增云 GPU 提供商的清单
│   └── adding-a-workload.md   # 新增服务的清单
├── providers/                 # 云 GPU 在哪跑
│   ├── README.md              # 提供商对比
│   ├── colab/                 # Google Colab
│   ├── amd-radeon-cloud/      # AMD Radeon Cloud
│   └── _template/             # 新提供商模板
└── workloads/                 # 云 GPU 上跑什么
    ├── README.md              # 服务总览
    ├── llm-uncensored/        # 无审查大模型：写小说 + 生图
    ├── video/                 # 视频生成：计划中
    └── _template/             # 新服务模板
```

## 约定

- 每个提供商目录自成一体：notebook、专属脚本、专属说明都在里面，换提供商不用翻别的目录。
- 每个服务目录只讲“这个服务是什么、接口长什么样、用什么模型”，不讲“在哪个云上怎么启动”，启动步骤在提供商目录。
- 密钥与每次启动都会变的 endpoint 只存在云盘 / 工作区里，绝不提交进仓库（`.gitignore` 已挡 `secret.key` / `endpoint.json`）。
- notebook 里的网关代码目前是各提供商内嵌一份，未来抽公共代码时统一放 `gateway/`，不要私自在两边改出两个版本。

[手机 GPU 控制台：申请显卡、确认硬件、选择模型](control/mobile/README.md)
