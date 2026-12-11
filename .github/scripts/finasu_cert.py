#!/usr/bin/env python3
"""从 APK 的 v2/v3 签名块里取出签名证书，输出 FinaSU 内核需要的 size 与 sha256。

用法：
    python3 finasu_cert.py <apk 或 apk 目录>

输出一行（多个不同证书时每行一个）：
    <0x 十六进制的 DER 证书长度> <DER 证书的 sha256>

FinaSU 的 kernel/Kbuild 用这两个值校验管理器：
    KSU_EXPECTED_SIZE=0x....
    KSU_EXPECTED_HASH=....
"""

import hashlib
import struct
import sys
from pathlib import Path

V2_BLOCK_ID = 0x7109871A
V3_BLOCK_ID = 0xF05368C0


def u32(buf, off):
    return struct.unpack_from("<I", buf, off)[0]


def u64(buf, off):
    return struct.unpack_from("<Q", buf, off)[0]


def extract_certs(data):
    magic_off = data.find(b"APK Sig Block 42")
    if magic_off == -1:
        return
    block_end = magic_off + 16
    block_size = u64(data, magic_off - 8)
    block_start = block_end - block_size - 8
    pairs = data[block_start + 8: block_end - 24]
    off = 0
    while off + 12 <= len(pairs):
        pair_len = u64(pairs, off)
        off += 8
        pair_id = u32(pairs, off)
        payload = pairs[off + 4: off + pair_len]
        if pair_id in (V2_BLOCK_ID, V3_BLOCK_ID):
            q = 4
            signers_end = 4 + u32(payload, 0)
            while q < signers_end:
                signer_len = u32(payload, q)
                q += 4
                signer = payload[q: q + signer_len]
                q += signer_len
                sd_len = u32(signer, 0)
                sd = signer[4: 4 + sd_len]
                r = 0
                digests_len = u32(sd, r)
                r += 4 + digests_len
                certs_len = u32(sd, r)
                r += 4
                cert_section = sd[r: r + certs_len]
                c = 0
                while c < certs_len:
                    cert_len = u32(cert_section, c)
                    c += 4
                    yield cert_section[c: c + cert_len]
                    c += cert_len
        off += pair_len


def apks_in(path):
    p = Path(path)
    if p.is_dir():
        return sorted(p.glob("*.apk"))
    return [p]


def main():
    if len(sys.argv) < 2:
        print("usage: finasu_cert.py <apk|dir> [<apk|dir> ...]", file=sys.stderr)
        return 2
    seen = set()
    for arg in sys.argv[1:]:
        for apk in apks_in(arg):
            try:
                data = apk.read_bytes()
            except OSError as exc:
                print(f"read {apk} failed: {exc}", file=sys.stderr)
                continue
            for cert in extract_certs(data):
                digest = hashlib.sha256(cert).hexdigest()
                if digest in seen:
                    continue
                seen.add(digest)
                print("0x%04x %s" % (len(cert), digest))
    if not seen:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
