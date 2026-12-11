#!/usr/bin/env python3
# 修复 SUSFS SELinux AV 辅助函数泄露策略 generation（seqno）的侧信道：
# /selinux/access 返回的 avd.seqno 会随策略重载变化，可被用来探测隐藏策略。
# 参考: LingLuo17/AnyKernel3 commit 48afab8
import os
import re

FILES = ["security/selinux/ss/services.c", "security/selinux/hooks.c"]
fixed = 0

for path in FILES:
    if not os.path.isfile(path):
        continue
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        text = f.read()
    m = re.search(r"void susfs_security_compute_av_user\(", text)
    if not m:
        continue
    end = text.find("\n}\n", m.start())
    if end < 0:
        print("%s: SUSFS AV helper is incomplete, skip" % path)
        continue
    body = text[m.start():end]
    if "avd->seqno = 1;" in body:
        print("%s: already fixed" % path)
        fixed += 1
        continue
    needle = "\tavd_init(policy, avd);"
    if body.count(needle) != 1:
        print("%s: unexpected avd_init count (%d), skip" % (path, body.count(needle)))
        continue
    body = body.replace(needle, needle + "\n\tavd->seqno = 1;", 1)
    text = text[:m.start()] + body + text[end:]
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(text)
    print("%s: SUSFS access results now report SELinux sequence 1" % path)
    fixed += 1

if not fixed:
    print("WARN: susfs_security_compute_av_user not found, side-channel fix skipped")
