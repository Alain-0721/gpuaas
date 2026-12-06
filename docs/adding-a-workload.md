# 新增服务：清单

新增一个服务（例如视频生成、语音、图像等）时，复制 `workloads/_template/`，按下面清单填满。

## 1. 新建目录

```
workloads/<workload-slug>/
└── README.md
```

`<workload-slug>` 用小写短横线，例如 `video`、`tts`、`image-gen`。

## 2. README 必须写清

- 这个服务是干什么的、对谁有用、输入输出长什么样
- 对外接口：路由、鉴权、请求/响应格式（尽量复用 OpenAI 兼容形状，实在复用不了就写清差异）
- 推荐模型 + 备选模型，按显存分档（参考 `workloads/llm-uncensored/README.md` 的表格写法）
- 推理引擎是什么（Ollama / vLLM / SGLang / ComfyUI / 其他），为什么选它
- 显存、上下文/时长、速度的最低要求

## 3. 落地时

- 先在一个提供商上跑通，再考虑移植到其他提供商
- 提供商的 notebook 里只加“启动这个服务”的部分，不要把服务说明复制一份过去
- 接口变了要同步改网关和所有已落地提供商的 notebook，不要只改一边

## 4. 同步更新

- `workloads/README.md` 服务总览表里加一行（状态：计划中 / 进行中 / 已落地）
- 顶层 `README.md` 的服务列表里加一项
