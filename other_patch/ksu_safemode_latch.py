#!/usr/bin/env python3
# 修复 KernelSU builtin 驱动的安全模式误判：
# 开机 post-fs-data 时 ksud 已经查过一次安全模式（返回 false），但驱动没有冻结结果，
# 而且音量键检测器没有被注销，导致之后日常按音量键累计到 3 次就把 safe_mode_flag
# 置真，管理器再查询时就显示“安全模式”。
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "kernel/runtime/ksud.c"
with open(path, encoding="utf-8", errors="surrogateescape") as f:
    s = f.read()

if "safe_mode_decided" in s:
    print("%s: already patched" % path)
    sys.exit(0)

changed = False

# 1) 增加冻结标记
old = "static bool safe_mode_flag = false;\n"
new = ("static bool safe_mode_flag = false;\n"
       "static bool safe_mode_decided = false;\n"
       "static bool safe_mode_result = false;\n")
if s.count(old) == 1:
    s = s.replace(old, new, 1); changed = True

# 2) 重写 ksu_is_safe_mode：第一次查询时冻结结果
m = re.search(r"bool ksu_is_safe_mode\(void\)\s*\{.*?\n\}", s, re.S)
if m:
    func = '''bool ksu_is_safe_mode(void)
{
	if (safe_mode_decided)
		return safe_mode_result;

	/* 开机阶段第一次查询时冻结结果：之后日常按音量键不再影响判断 */
	safe_mode_decided = true;
	safe_mode_result = safe_mode_flag;

	/* stop hook first! */
	stop_input_hook();

	if (!safe_mode_flag)
		return false;

	pr_info("volume keys pressed max times, safe mode detected!\\n");
	return true;
}'''
    s = s[:m.start()] + func + s[m.end():]; changed = True

# 3) 判定后忽略后续按键事件
m = re.search(r"(static void vol_detector_event\(struct input_handle \*handle, unsigned int type, unsigned int code, int value\)\s*\{\n)", s)
if m and "if (safe_mode_decided)" not in s:
    s = s[:m.end()] + "\tif (safe_mode_decided)\n\t\treturn;\n\n" + s[m.end():]; changed = True

# 4) 即使 ksu_input_hook 已关，也要注销音量键检测器
old_stop = "static void stop_input_hook(void)\n{\n    if (!ksu_input_hook) {\n        return;\n    }"
new_stop = "static void stop_input_hook(void)\n{\n    if (!ksu_input_hook) {\n        vol_detector_exit();\n        return;\n    }"
if s.count(old_stop) == 1:
    s = s.replace(old_stop, new_stop, 1); changed = True

if not changed:
    print("WARN: %s: patterns not found, safe-mode patch skipped" % path)
    sys.exit(0)

with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(s)
print("%s: safe-mode decision latched (no more false safe mode from daily volume keys)" % path)
