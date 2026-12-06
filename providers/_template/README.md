# 新提供商模板

复制整个 `providers/_template/` 目录，改名为 `providers/<provider-slug>/`，按 `docs/adding-a-provider.md` 的清单填满。

```
providers/<provider-slug>/
├── README.md
└── notebook/<provider>_<workload>.ipynb
```

必填：

- 怎么开户、怎么计费、能分到什么卡
- 模型缓存能不能持久化
- 网络注意事项
- 怎么拿到公网地址、地址变了怎么同步
