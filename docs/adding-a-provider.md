# 新增云 GPU 提供商：清单

新增一个提供商时，复制 `providers/_template/`，按下面清单填满，不要改顶层结构。

## 1. 新建目录

```
providers/<provider-slug>/
├── README.md
└── notebook/<provider>_<workload>.ipynb   # 至少先落地一个服务
```

`<provider-slug>` 用小写短横线，例如 `amd-radeon-cloud`、`kaggle`、`vast-ai`。

## 2. README 必须写清

- 怎么开户、怎么计费/换算力（积分、单价、每日上限、同时只能跑几个实例）
- 能分到什么卡、多少显存、对应哪个服务档位
- 镜像/环境版本（以实例里实测为准，不要只抄官网首页）
- 模型缓存能不能持久化（Drive / 持久化挂载 / 每次重下），重下要多久、多少钱
- 网络注意事项（代理、GitHub / Hugging Face 能不能直连、需不需要镜像）
- 怎么拿到公网地址、地址变了怎么同步到本机

## 3. Notebook 必须做到

- 第一步：检测显卡型号 + 显存，显存不够时明确预警，不要静默跑 CPU
- 密钥默认不打印（设一个 `SHOW_API_KEY_IN_OUTPUT = False` 之类的开关）
- 只从官方源下载二进制/安装包，不走第三方代理镜像
- 网关接口与 `workloads/<服务>/README.md` 里定义的一致（路由、鉴权、参数归一化）
- 最后一步：双专线/对应服务的自检，通过才算跑通

## 4. 同步更新

- `providers/README.md` 对比表里加一行
- 顶层 `README.md` 的提供商列表里加一项
- 如果这个提供商有专属的本机同步脚本，放在提供商自己的 `scripts/` 里，不要放顶层
