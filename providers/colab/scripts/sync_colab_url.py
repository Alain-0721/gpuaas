import re
import sys
import urllib.request
from pathlib import Path

PATCH_PATH = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"


def extract_root_url(raw: str) -> str:
    s = raw.strip().rstrip("/")
    m = re.search(r"https?://[a-zA-Z0-9.-]+(?::\d+)?", s)
    if not m:
        raise ValueError(f"无法识别有效的网址: {raw}")
    return m.group(0)


def main():
    print("=" * 62)
    print("🔄 Colab 双专线网址一键同步工具 (自动更新 dsh 文笔+生图双通道)")
    print("=" * 62)
    raw = sys.argv[1] if len(sys.argv) > 1 else input("请粘贴 Colab 第3步输出的 https://xxxx.trycloudflare.com 网址并回车:\n> ")
    root_url = extract_root_url(raw)

    if not PATCH_PATH.exists():
        print(f"❌ 未找到配置文件: {PATCH_PATH}")
        return 1

    text = PATCH_PATH.read_text(encoding="utf-8")
    rp_url = f"{root_url}/rp/v1"
    agent_url = f"{root_url}/agent/v1"

    new_text, n1 = re.subn(
        r"(colab-uncensored:[\s\S]*?baseURL:\s*)https?://[^\s\r\n]+",
        rf"\g<1>{rp_url}",
        text,
        count=1,
    )
    new_text, n2 = re.subn(
        r"(colab-agent:[\s\S]*?baseURL:\s*)https?://[^\s\r\n]+",
        rf"\g<1>{agent_url}",
        new_text,
        count=1,
    )

    if n1 == 0 and n2 == 0:
        print("❌ 未在 cordis.patch.yml 中定位到 colab-uncensored / colab-agent 条目！")
        return 1

    PATCH_PATH.write_text(new_text, encoding="utf-8")
    print(f"\n✅ 已成功写入本机 dsh 配置:")
    print(f"   • 🎭 文笔RP专线   -> {rp_url}")
    print(f"   • 🎨 生图Agent专线 -> {agent_url}")

    try:
        with urllib.request.urlopen(f"{root_url}/health", timeout=8) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            print(f"✅ 连通性自检通过 (/health): {body}")
    except Exception as exc:
        print(f"⚠️ 本地直连/代理提示: 暂时无法访问 {root_url}/health ({exc})")
        print("   请确认 Colab 第3步正在运行，且本机代理已开启系统代理/TUN并放行 trycloudflare.com。")

    print("\n🚀 现在直接在 dsh 中发消息即可使用（无需重启密钥）！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
