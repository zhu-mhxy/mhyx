# -*- coding: utf-8 -*-
"""
抓宝宝任务子窗口（PyQt5）

点击主面板【抓宝宝】按钮后弹出，包含四组操作：
────────────────────────────────────────
1. 【初始化】：店铺定位状态（店铺名 + 绿勾/红叉）、10 页召唤兽类型与需求数量
   （类型与数量 1 对 1，需求数量 = 16 - 已有数量）；
2. 【校准】：确定各种窗口/图标位置，逐项显示绿勾/红叉（如背包合成旗）；
3. 【开始】：启动后台抓宝宝任务；
4. 【结束】：停止后台抓宝宝任务。

约定
────
1. 后端检查/数据统一由 _query_init_info() / _check_item() 提供；
   界面只负责把 bool 渲染成绿勾 ✓ / 红叉 ✗，不涉及截图/鼠标/键盘/模型调用。
2. _query_init_info() 当前返回演示数据（10 页召唤兽类型与已有数量，
   类型取自网易官网 xyq.163.com 携带等级表，与后端 BAOBAO_DICT 键一致）；
   后续由后端提供时只替换该函数，渲染与布局无需改动。
3. 开始/结束复用主窗口的进程管道（log_queue / cmd_queue / stop_event）。
4. 窗口绑定改为主窗口【初始化】弹窗手动点选（drive.win_capture.list_all_windows），
   本面板只读取绑定结果显示「游戏窗口」行，不自行枚举窗口。
"""
import os
import sys
from datetime import datetime
from html import escape as html_escape
from pathlib import Path

# ── Qt 平台插件路径（独立运行本模块时也需设置，顺序须在 import PyQt5 之前）──
try:
    import PyQt5 as _pyqt5_pkg
    _qt_plugins = Path(_pyqt5_pkg.__file__).resolve().parent / "Qt5" / "plugins" / "platforms"
    if _qt_plugins.is_dir():
        os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(_qt_plugins))
except Exception:
    pass

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView, QDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout,
)

# ── 子窗口专用样式，配色与主面板一致 ──
QSS_ZBB = """
QDialog { background: #ffffff; }
QGroupBox {
    background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px;
    margin-top: 10px; font-size: 10pt; color: #1f2733;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; color: #2563eb; font-weight: bold; }
QPushButton {
    background: #e8edf3; color: #1f2733; border: none; border-radius: 4px;
    padding: 7px 14px; font-size: 10pt;
}
QPushButton:hover:!disabled { background: #d6dde6; }
QPushButton:disabled { color: #a0aab8; background: #eef1f5; }
QPushButton#accent { background: #2563eb; color: #ffffff; }
QPushButton#accent:hover { background: #1d4ed8; }
QPushButton#danger { background: #dc2626; color: #ffffff; }
QPushButton#danger:hover { background: #b91c1c; }
QLabel { color: #1f2733; font-size: 10pt; }
QLabel#field { color: #64748b; min-width: 96px; }
QLabel#value { color: #1f2733; }
QLabel#mark { font-size: 13pt; font-weight: bold; }
QTableWidget {
    background: #ffffff; color: #1f2733; border: 1px solid #e2e8f0;
    gridline-color: #e2e8f0; font-size: 9pt;
}
QHeaderView::section {
    background: #f4f6f9; color: #475569; font-weight: bold;
    border: none; border-bottom: 1px solid #e2e8f0; padding: 5px;
}
QTextEdit { background: #f8fafc; color: #1f2733; border: 1px solid #e2e8f0; font-size: 9pt; }
"""

# 日志级别配色（与主面板一致）
LOG_COLORS = {
    "info": "#1f2733", "success": "#15803d", "warning": "#b45309",
    "error": "#dc2626", "accent": "#2563eb",
}


class ZhuaBaoBaoWindow(QDialog):
    """抓宝宝任务子窗口：初始化 / 校准 / 开始 / 结束。"""

    TASK_NAME = "抓宝宝"
    TARGET_TOTAL = 16          # 店铺每页目标存放上限，需求数量 = 16 - 已有数量
    SHOP_PAGES = 10            # 商店页数，每页对应 1 个召唤兽类型（1 对 1）

    # 10 页召唤兽类型（取自网易官网 xyq.163.com 携带等级表，与后端 BAOBAO_DICT 键一致）
    # 后续由后端提供时，此项仅作演示默认值，实际以 _query_init_info() 返回的 pages 为准
    PET_TYPE_DEMO = (
        "老虎", "黑熊", "小龙女", "狼", "虾兵",
        "蟹将", "牛妖", "野鬼", "僵尸", "兔子怪",
    )
    # 演示用已有数量（与 PET_TYPE_DEMO 按索引 1 对 1）
    EXISTING_DEMO = (8, 12, 0, 16, 5, 3, 10, 15, 2, 7)

    # 校准项：(界面字段名, 后端检查 key)
    CALIBRATION_ITEMS = (
        ("背包合成旗", "bag_flag"),
        ("商会总管", "shop_npc"),
        ("操作栏", "action_bar"),
        ("战斗确认", "fight_confirm"),
    )

    def __init__(self, main_ui=None):
        super().__init__(main_ui)
        self.main_ui = main_ui
        self._init_ok = False        # 店铺定位是否成功
        self._calib_ok = False       # 校准是否全部通过
        self._rows = {}              # {字段名: {"value": QLabel, "mark": QLabel}}
        self.page_table = None       # 10 页召唤兽表格
        self._build_ui()

    # ═══════════════════════════════════════════════════════════════
    #  界面构建
    # ═══════════════════════════════════════════════════════════════
    def _build_ui(self):
        self.setWindowTitle("抓宝宝 · 任务面板")
        self.resize(640, 800)
        self.setMinimumSize(560, 620)
        self.setStyleSheet(QSS_ZBB)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)

        title = QLabel("🐾 抓宝宝任务面板")
        title.setStyleSheet("font-size:14pt; font-weight:bold; color:#2563eb;")
        root.addWidget(title)

        # ── 初始化区 ──
        g_init = QGroupBox("初始化")
        v_init = QVBoxLayout(g_init)
        btn_init = QPushButton("初始化")
        btn_init.setCursor(Qt.PointingHandCursor)
        btn_init.clicked.connect(self.on_init)
        v_init.addWidget(btn_init)
        self._rows["game_window"] = self._add_row(v_init, "游戏窗口", "未绑定")
        self._rows["shop"] = self._add_row(v_init, "店铺定位", "未检测")

        # 10 页召唤兽表格：每页 1 个类型 + 对应数量（1 对 1）
        self.page_table = QTableWidget(self.SHOP_PAGES, 4)
        self.page_table.setHorizontalHeaderLabels(["页码", "召唤兽类型", "已有数量", "需求数量"])
        self.page_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.page_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.page_table.verticalHeader().setVisible(False)
        self.page_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.page_table.verticalHeader().setDefaultSectionSize(24)  # 10 页尽量一屏可见
        v_init.addWidget(self.page_table, 1)
        root.addWidget(g_init, 1)

        # ── 校准区 ──
        g_cal = QGroupBox("校准（窗口 / 图标定位）")
        v_cal = QVBoxLayout(g_cal)
        btn_cal = QPushButton("校准")
        btn_cal.setCursor(Qt.PointingHandCursor)
        btn_cal.clicked.connect(self.on_calibrate)
        v_cal.addWidget(btn_cal)
        for field, key in self.CALIBRATION_ITEMS:
            self._rows[key] = self._add_row(v_cal, field, "未检测")
        root.addWidget(g_cal)

        # ── 开始 / 结束 ──
        h_ops = QHBoxLayout()
        btn_start = QPushButton("开始")
        btn_start.setObjectName("accent")
        btn_start.setCursor(Qt.PointingHandCursor)
        btn_start.clicked.connect(self.on_start)
        btn_end = QPushButton("结束")
        btn_end.setObjectName("danger")
        btn_end.setCursor(Qt.PointingHandCursor)
        btn_end.clicked.connect(self.on_end)
        h_ops.addWidget(btn_start)
        h_ops.addWidget(btn_end)
        h_ops.addStretch(1)
        root.addLayout(h_ops)

        # ── 日志区 ──
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        root.addWidget(self.log_view, 1)

    def _add_row(self, layout, field, initial):
        """添加一行「字段名 + 值 + 勾叉标记」，返回该行组件引用。"""
        row = QHBoxLayout()
        name = QLabel(field)
        name.setObjectName("field")
        value = QLabel(initial)
        value.setObjectName("value")
        mark = QLabel("")
        mark.setObjectName("mark")
        mark.setFixedWidth(20)
        row.addWidget(name)
        row.addWidget(value, 1)
        row.addWidget(mark)
        layout.addLayout(row)
        return {"value": value, "mark": mark}

    # ═══════════════════════════════════════════════════════════════
    #  勾叉渲染
    # ═══════════════════════════════════════════════════════════════
    @staticmethod
    def mark_text(ok):
        """检查结果 -> 勾叉文本。True 绿勾 / False 红叉 / None 留空。"""
        if ok is None:
            return ""
        return "✓" if ok else "✗"

    def _set_mark(self, row, ok):
        """把检查结果渲染到指定行的标记标签。"""
        mark = row["mark"]
        mark.setText(self.mark_text(ok))
        if ok is None:
            mark.setStyleSheet("")
        elif ok:
            mark.setStyleSheet("color:#15803d;")
        else:
            mark.setStyleSheet("color:#dc2626;")

    # ═══════════════════════════════════════════════════════════════
    #  后端检查接口（当前为演示数据，接入真实后端时只替换这两处）
    # ═══════════════════════════════════════════════════════════════
    def _query_init_info(self):
        """初始化数据：店铺名 + 定位状态 + 10 页召唤兽（类型/已有数量 1 对 1）。

        后续由后端提供时，返回同样结构即可：
            {
                "shop_name": str, "shop_ok": bool,
                "pages": [{"page": int, "pet_type": str, "existing_count": int}, ...]
            }
        界面按 pages 长度动态铺设表格，需求数量由 calc_need_count() 推导。
        """
        pages = [
            {"page": i + 1, "pet_type": name, "existing_count": existing}
            for i, (name, existing) in enumerate(zip(self.PET_TYPE_DEMO, self.EXISTING_DEMO))
        ]
        return {
            "shop_name": "长安商会·1号店",
            "shop_ok": True,
            "pages": pages,
        }

    def _check_item(self, key):
        """校准项检查。

        :param key: CALIBRATION_ITEMS 中登记的 key
        :return: (ok: bool, detail: str)
        """
        demo = {
            "bag_flag": (True, "背包内已找到"),
            "shop_npc": (True, "已定位"),
            "action_bar": (True, "已定位"),
            "fight_confirm": (False, "未找到"),
        }
        return demo.get(key, (False, "检查项未实现"))

    @classmethod
    def calc_need_count(cls, existing_count, total=None):
        """需求数量 = 上限 - 已有数量，结果不小于 0。"""
        total = cls.TARGET_TOTAL if total is None else total
        try:
            return max(0, int(total) - int(existing_count))
        except (TypeError, ValueError):
            return int(total)

    # ═══════════════════════════════════════════════════════════════
    #  10 页表格渲染
    # ═══════════════════════════════════════════════════════════════
    def _render_pages(self, pages):
        """把后端提供的 10 页数据渲染到表格（类型与数量 1 对 1）。"""
        self.page_table.setRowCount(len(pages))
        for r, page in enumerate(pages):
            pet_type = str(page.get("pet_type") or "")
            existing = page.get("existing_count", 0)
            need = self.calc_need_count(existing)
            self.page_table.setItem(r, 0, QTableWidgetItem(f"第{page.get('page', r + 1)}页"))
            self.page_table.setItem(r, 1, QTableWidgetItem(pet_type))
            self.page_table.setItem(r, 2, QTableWidgetItem(str(existing)))
            self.page_table.setItem(r, 3, QTableWidgetItem(str(need)))

    # ═══════════════════════════════════════════════════════════════
    #  按钮动作
    # ═══════════════════════════════════════════════════════════════
    def on_init(self):
        """初始化：弹窗点选绑定游戏窗口 -> 店铺定位 -> 10 页召唤兽数据。"""
        self._log("请在弹窗中点选要绑定的游戏窗口 ...", "accent")

        # 复用主窗口的窗口绑定逻辑（弹窗手动点选，不再按标题匹配）
        bound_ok = False
        if self.main_ui is not None and hasattr(self.main_ui, "init"):
            bound_ok = bool(self.main_ui.init())
        else:
            # 未挂主窗口时（独立调试）直接弹窗选窗口
            try:
                from UI.ui_window_picker import pick_window
                selected = pick_window(self)
                if selected and self.main_ui is not None:
                    self.main_ui.bound_hwnd = int(selected[0])
                    self.main_ui.bound_title = selected[1] or ""
                    self.main_ui.window_ready = True
                    bound_ok = True
            except Exception as exc:
                self._log(f"窗口选择失败: {exc}", "error")

        win_title = ""
        if self.main_ui is not None:
            win_title = getattr(self.main_ui, "bound_title", "") or ""
        self._rows["game_window"]["value"].setText(win_title or "未绑定")
        self._set_mark(self._rows["game_window"], bound_ok)
        if not bound_ok:
            self._log("未绑定游戏窗口，后续操作不可用", "warning")
            return False
        self._log(f"游戏窗口已绑定：{win_title} ✓", "success")

        self._log("正在初始化店铺定位 ...", "accent")
        info = self._query_init_info()
        shop_ok = bool(info.get("shop_ok"))
        pages = info.get("pages") or []

        self._rows["shop"]["value"].setText(str(info.get("shop_name") or "未获取"))
        self._set_mark(self._rows["shop"], shop_ok)
        self._render_pages(pages)

        self._init_ok = shop_ok
        self._log(f"店铺定位：{info.get('shop_name')} {self.mark_text(shop_ok)}",
                  "success" if shop_ok else "error")
        self._log(f"已载入 {len(pages)} 页召唤兽类型与需求数量", "info")
        for page in pages:
            existing = page.get("existing_count", 0)
            self._log(f"  第{page.get('page', '?')}页 {page.get('pet_type')}: "
                      f"已有 {existing} / 需求 {self.calc_need_count(existing)}", "info")
        return shop_ok

    def on_calibrate(self):
        """校准：逐项检查窗口/图标定位，渲染绿勾/红叉。"""
        self._log("开始校准各项窗口 / 图标位置 ...", "accent")
        all_ok = True
        for field, key in self.CALIBRATION_ITEMS:
            ok, detail = self._check_item(key)
            ok = bool(ok)
            self._rows[key]["value"].setText(str(detail))
            self._set_mark(self._rows[key], ok)
            all_ok = all_ok and ok
            self._log(f"{field}：{detail} {self.mark_text(ok)}",
                      "success" if ok else "error")
        self._calib_ok = all_ok
        self._log("校准完成：全部正常" if all_ok else "校准完成：存在异常项",
                  "success" if all_ok else "warning")
        return all_ok

    def on_start(self):
        """开始：启动后台抓宝宝任务。"""
        main = self.main_ui
        if main is None or not getattr(main, "window_ready", False):
            self._log("请先在【初始化】中完成游戏窗口查找", "warning")
            return False
        main.task = self.TASK_NAME
        ok = main.start_task()
        self._log("已下发【开始抓宝宝】任务" if ok else "任务启动失败",
                  "success" if ok else "error")
        return ok

    def on_end(self):
        """结束：停止后台抓宝宝任务。"""
        main = self.main_ui
        if main is None:
            self._log("未绑定主窗口，无法结束任务", "warning")
            return False
        ok = main.end_task()
        self._log("已下发【结束任务】" if ok else "当前没有运行中的任务",
                  "info" if ok else "warning")
        return ok

    # ═══════════════════════════════════════════════════════════════
    #  日志：转发到主窗口 Console + 子窗口日志区
    # ═══════════════════════════════════════════════════════════════
    def _log(self, message, level="info"):
        color = LOG_COLORS.get(level, LOG_COLORS["info"])
        ts = datetime.now().strftime("%H:%M:%S")
        html = (f'<span style="color:{LOG_COLORS.get("timestamp", "#64748b")}">[{ts}] </span>'
                f'<span style="color:{color}">{html_escape(str(message))}</span>')
        self.log_view.append(html)

        main = self.main_ui
        if main is not None and hasattr(main, "write_log"):
            main.write_log(f"[抓宝宝] {message}", level)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = ZhuaBaoBaoWindow()
    w.show()
    sys.exit(app.exec_())
