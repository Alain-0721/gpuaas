# 新服务模板

复制整个 `workloads/_template/` 目录，改名为 `workloads/<workload-slug>/`，按 `docs/adding-a-workload.md` 的清单填满。

必填：

- 这个服务是干什么的、输入输出长什么样
- 对外接口（路由、鉴权、请求/响应格式）
- 推荐模型 + 备选模型，按显存分档
- 推理引擎是什么，为什么选它
