# 手机 GPU 控制台

手机访问中转服务器的 HTTPS 地址加 `/colab-control/`。管理密码用于登录控制台，模型 API 使用独立的客户端密钥。

## 申请和启动

1. 选择 Google Colab 或 AMD Radeon。Colab 可以选择多张 GPU，点选顺序决定申请顺序。A100 的 80 GB 选项会向 Colab 请求高 RAM，实际显存以运行时读取值为准。AMD 使用此账号已配置的 ROCm 资源规格。
2. 点「申请 GPU」，或点「仅检测已有实例」查看当前资源。Colab 只复用本控制台已识别的会话。选中容量重试时，每轮会尝试所选列表，随后间隔 1、3、5 分钟再试，最多四轮。
3. 确认实际卡型、总显存和当前空闲显存，点「接受这张 GPU」。确认窗口为十分钟。本次新建的实例在未确认时到期释放，已有实例到期保留。
4. 选择具体模型或「自动推荐」。推荐选项会显示本次建议的模型。点「启动模型」后才执行部署。模型列表以显存预算预筛，启动时再次探测硬件。最终会通过固定 API 发送带随机校验串的请求。
5. 用完可以释放 GPU，AMD 的按钮会明确要求确认销毁。Colab 临时磁盘和 AMD 系统盘上的临时下载随实例释放而丢失。AMD 创建时启用持久卷，权重优先放在持久卷，空间不足时使用系统盘缓存。当前控制台只对**接受前**的等待设置自动释放。

## Colab 授权和缓存

在 Google Colab 页展开「Google 账号授权」。点击「开始授权」，打开 Google 官方授权链接，批准后将授权码贴入同一控制页。应用在服务器交换令牌，并在服务账号的私有状态目录保存 Google 授权。浏览器断开后，部署作业仍由服务器处理。

服务器需要能连通 Google OAuth、Colab API、运行时和相关文件服务。仅在已有合法可用的出站代理时，在 `/etc/gpuaas-control/network.env` 配置 `COLAB_HTTPS_PROXY`，将文件设为仅管理员可读后重启 `gpuaas-control.service`。此设置只用于 Google 通信。授权页会先进行连通性检查。可在 Google 账号的第三方应用授权页撤销权限。

手机模式使用 Colab 官方 CLI 在远程内核执行日常主力 Notebook。选定的模型和凭据通过私有文件传入，凭据不出现在命令参数中。若运行时已挂载 Drive，就复用 Drive 模型目录；新运行时默认在实例磁盘缓存模型，重新分配实例可能需要重新下载。网页手动运行 Notebook 保留原有 Drive 授权流程。

## 阿里云运行环境

服务源码位于 `/opt/gpuaas-control`，监听 `127.0.0.1:18002`，Caddy 仅通过 HTTPS 的 `/colab-control/*` 转发。后台状态保存在 `/var/lib/gpuaas-control`。现有的 AMD 自动登记服务提供 `/opt/amd-gpu-discovery/discovery.py` 和已配对的 CLI 账号。Colab 和 AMD 各自沿用原有固定中转。

部署到现有中转主机时，使用 Python 3.13 的虚拟环境，安装 `requirements.txt`，将三个 AMD Notebook 和 Colab 日常主力版拷贝到应用的 `notebooks/` 子目录。随附的 systemd 单元从 `/etc/gpuaas-control/` 加载四个凭据：

| 文件 | 用途 |
| --- | --- |
| `login.sha256` | 随机管理密码的 SHA-256 十六进制摘要 |
| `cookie.key` | 签发登录会话的随机密钥 |
| `client.key` | 测试固定推理 API 的客户端凭据 |
| `relay-ssh` | Colab 建立反向转发的专用 SSH 私钥 |

在 `/etc/gpuaas-control/control.env` 设置 `CONTROL_ORIGIN=https://你的中转域名`。凭据目录权限为 0700，文件为 0600。Caddy 将 `/colab-control/*` 转发到本机 18002 端口。在 systemd 中启用服务后，通过 HTTPS 访问 `/colab-control/api/who` 可检查登录入口。模型状态记录最后一次验证的时间。服务重启后，未完成操作进入待核对状态，以便查看云端已有资源。

## 检查

在应用目录运行 `venv/bin/python -m unittest -v test_control`。用例在临时状态目录运行，使用模拟供应商验证降级、选卡顺序、接受前禁止选择模型、手动与自动模型、会话确认超时及登录校验。
