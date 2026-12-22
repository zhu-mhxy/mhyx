# -*- coding: utf-8 -*-
"""
抓宝宝子窗口 - 纯逻辑校验脚本

仅验证代码逻辑是否存在明显错误，**不涉及**截图 / 鼠标 / 键盘 / 模型等真实环境调用。
校验项：模块导入、勾叉渲染、需求数量计算、10 页 1 对 1 数据、校准项、主窗口接入点、
窗口选择弹窗（格式化/表头/接口）、后端 bound_hwnd 优先逻辑（均为 AST/纯逻辑，不触发真实枚举）。
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))


# ── 1) 语法检查（不执行模块，纯 AST 解析）──
for rel in ("UI/ui_zhuabaobao.py", "UI/ui_main.py", "UI/ui_window_picker.py",
            "drive/win_capture.py", "backend/backend_main.py"):
    try:
        ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        check(f"语法解析 {rel}", True)
    except SyntaxError as exc:
        check(f"语法解析 {rel}", False, str(exc))

# ── 2) 导入子窗口模块（仅 import，不实例化、不触发真实调用）──
try:
    from UI.ui_zhuabaobao import ZhuaBaoBaoWindow
    check("子窗口模块导入", True)
except Exception as exc:
    check("子窗口模块导入", False, f"{type(exc).__name__}: {exc}")
    ZhuaBaoBaoWindow = None

if ZhuaBaoBaoWindow is not None:
    # ── 3) 勾叉渲染逻辑 ──
    check("勾叉渲染 True -> 绿勾", ZhuaBaoBaoWindow.mark_text(True) == "✓")
    check("勾叉渲染 False -> 红叉", ZhuaBaoBaoWindow.mark_text(False) == "✗")
    check("勾叉渲染 None -> 空", ZhuaBaoBaoWindow.mark_text(None) == "")

    # ── 4) 需求数量计算 = 16 - 已有 ──
    check("需求数量 8 -> 8", ZhuaBaoBaoWindow.calc_need_count(8) == 8)
    check("需求数量 16 -> 0", ZhuaBaoBaoWindow.calc_need_count(16) == 0)
    check("需求数量 20 -> 0(下限)", ZhuaBaoBaoWindow.calc_need_count(20) == 0)
    check("需求数量 非法值 -> 16", ZhuaBaoBaoWindow.calc_need_count("abc") == 16)

    # ── 5) 10 页 1 对 1 数据 ──
    check("商店页数 = 10", ZhuaBaoBaoWindow.SHOP_PAGES == 10)
    check("演示类型 10 个", len(ZhuaBaoBaoWindow.PET_TYPE_DEMO) == 10)
    check("演示已有数量 10 个", len(ZhuaBaoBaoWindow.EXISTING_DEMO) == 10)
    check("类型与数量 1 对 1",
          len(ZhuaBaoBaoWindow.PET_TYPE_DEMO) == len(ZhuaBaoBaoWindow.EXISTING_DEMO))

    # 仅创建空壳实例（不调用 __init__，不构建 UI / 不触发真实调用）
    dummy = ZhuaBaoBaoWindow.__new__(ZhuaBaoBaoWindow)
    info = ZhuaBaoBaoWindow._query_init_info(dummy)
    pages = info.get("pages") or []
    check("初始化数据含必需字段",
          all(k in info for k in ("shop_name", "shop_ok", "pages")), str(info.keys()))
    check("初始化返回 10 页", len(pages) == 10, f"实际 {len(pages)} 页")
    check("页码连续 1..10", [p["page"] for p in pages] == list(range(1, 11)))
    check("每页数据字段完整",
          all(all(k in p for k in ("page", "pet_type", "existing_count")) for p in pages))
    check("类型无重复", len({p["pet_type"] for p in pages}) == 10)
    check("类型取自官网且与后端一致",
          set(ZhuaBaoBaoWindow.PET_TYPE_DEMO) <= {
              "老虎", "黑熊", "小龙女", "狼", "虾兵", "蟹将", "牛妖", "野鬼", "僵尸", "兔子怪"
          }, str(ZhuaBaoBaoWindow.PET_TYPE_DEMO))
    check("每页需求数量 = 16 - 已有",
          all(p["existing_count"] + ZhuaBaoBaoWindow.calc_need_count(p["existing_count"]) == 16
              for p in pages))

    # ── 6) 校准项 ──
    keys = [k for _f, k in ZhuaBaoBaoWindow.CALIBRATION_ITEMS]
    check("校准项含背包合成旗", "bag_flag" in keys, str(keys))
    check("校准项接口返回 (ok, detail)",
          all(len(ZhuaBaoBaoWindow._check_item(dummy, k)) == 2 for k in keys))

# ── 7) 主窗口接入点（AST 静态检查，不实例化 UI）──
main_src = (ROOT / "UI/ui_main.py").read_text(encoding="utf-8")
check("主窗口含 _open_zbb_window 方法", "def _open_zbb_window(" in main_src)
check("抓宝宝按钮走弹窗分支", 'if name == "抓宝宝":' in main_src)
check("主窗口含 zbb_window 引用", "self.zbb_window = None" in main_src)
check("抓宝宝按钮默认解禁", 'btn.setEnabled(name == "抓宝宝")' in main_src)
check("任务按钮解禁逻辑排除抓宝宝",
      'True if name == "抓宝宝" else bool(enabled)' in main_src)

# ── 8) 窗口选择弹窗（纯逻辑：导入 + 静态方法 + 表头，不弹窗不枚举）──
try:
    from UI.ui_window_picker import WindowPickerDialog
    check("窗口选择弹窗模块导入", True)
except Exception as exc:
    check("窗口选择弹窗模块导入", False, f"{type(exc).__name__}: {exc}")
    WindowPickerDialog = None

if WindowPickerDialog is not None:
    check("HWND 格式化 0x 十六进制", WindowPickerDialog.format_hwnd(12345) == "0x3039")
    check("HWND 格式化容错", WindowPickerDialog.format_hwnd("abc") == "abc")
    check("窗口表头含标题/进程/句柄",
          WindowPickerDialog.COLUMNS == ("#", "窗口标题", "进程", "句柄(HWND)"),
          str(WindowPickerDialog.COLUMNS))

picker_src = (ROOT / "UI/ui_window_picker.py").read_text(encoding="utf-8")
check("弹窗调用 drive 封装函数枚举窗口", "list_all_windows" in picker_src)
check("弹窗不自行调用 EnumWindows", "EnumWindows(" not in picker_src)

# ── 9) 后端 bound_hwnd 优先（AST 静态检查，不实例化 Backend）──
backend_src = (ROOT / "backend/backend_main.py").read_text(encoding="utf-8")
check("后端接收 bound_hwnd 参数", "bound_hwnd=0" in backend_src)
check("后端优先校验绑定句柄", "is_window_alive(self.bound_hwnd)" in backend_src)
check("后端标题查找兜底", "find_game_windows()" in backend_src)
check("子进程入口透传 bound_hwnd",
      "bound_hwnd=bound_hwnd" in backend_src)

# ── 10) drive 层窗口枚举封装（AST 检查，不实际枚举）──
capture_src = (ROOT / "drive/win_capture.py").read_text(encoding="utf-8")
check("drive 含 list_all_windows 封装", "def list_all_windows(" in capture_src)
check("drive 含句柄有效性校验", "def is_window_alive(" in capture_src)
check("list_all_windows 排除自身进程", "self_pid = os.getpid()" in capture_src)

# ── 输出 ──
for name, ok, detail in results:
    mark = "✓" if ok else "✗"
    line = f"[{mark}] {name}"
    if detail:
        line += f"  ({detail})"
    print(line)

failed = [n for n, ok, _d in results if not ok]
print(f"\n总计 {len(results)} 项，通过 {len(results) - len(failed)} 项，失败 {len(failed)} 项")
sys.exit(1 if failed else 0)
