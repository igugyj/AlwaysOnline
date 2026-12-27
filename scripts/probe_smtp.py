"""临时探路：给白名单第一个地址发一封测试邮件。"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

# Windows 控制台默认 GBK，非 ASCII 输出会炸，降级为替换字符
sys.stdout.reconfigure(errors="replace")

from email.message import EmailMessage  # noqa: E402
from email.utils import make_msgid  # noqa: E402

from common.smtp import open_smtp  # noqa: E402
from keepalive.config import load_config  # noqa: E402

config = load_config()
if not config.whitelist:
    print("Whitelist is empty, please configure WHITELIST_EMAILS")
    sys.exit(1)

msg = EmailMessage()
msg["From"] = config.control_email
msg["To"] = config.whitelist[0]
msg["Subject"] = "[PROBE] SMTP connectivity test"
msg["Message-ID"] = make_msgid(domain=config.control_email.split("@")[-1])
msg.set_content("If you see this, SMTP is working.")

with open_smtp(config.smtp_host, config.smtp_port) as smtp:
    smtp.login(config.control_email, config.control_pass)
    smtp.send_message(msg)
print("Sent to", config.whitelist[0])
