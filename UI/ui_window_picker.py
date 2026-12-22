# -*- coding: utf-8 -*-
"""
窗口选择弹窗（PyQt5）

列出当前所有可见应用窗口，由使用者手动点选完成游戏窗口绑定，
替代原「按窗口标题关键字模糊匹配」的方式（标题相同/包含关键字时易误识别）。

约定
────
1. 窗口枚举统一调用 drive.win_capture.list_all_windows()（已封装函数），
   本模块不自行调用 EnumWindows / ctypes；
2. 选中结果以 self.selected = (hwnd, title, exe) 暴露，
   便捷函数 pick_window() 返回该三元组，取消返回 None；
3. 仅逻辑与界面，不涉及截图 / 鼠标 / 键盘 / 模型调用。
"""
import os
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
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

QSS_PICKER = """
QDialog { background: #ffffff; }
QLabel { color: #1f2733; font-size: 10pt; }
QLabel#hint { color: #64748b; font-size: 9pt; }
QTableWidget {
    background: #ffffff; color: #1f2733; border: 1px solid #e2e8f0;
    gridline-color: #e2e8f0; font-size: 9pt;
}
QHeaderView::section {
    background: #f4f6f9; color: #475569; font-weight: bold;
    border: none; border-bottom: 1px solid #e2e8f0; padding: 5px;
}
QPushButton {
    background: #e8edf3; color: #1f2733; border: none; border-radius: 4px;
    padding: 7px 16px; font-size: 10pt;
}
QPushButton:hover:!disabled { background: #d6dde6; }
QPushButton#accent { background: #2563eb; color: #ffffff; }
QPushButton#accent:hover { background: #1d4ed8; }
"""


class WindowPickerDialog(QDialog):
    """窗口选择弹窗：列出所有可见窗口，点选一行后确定。"""

    COLUMNS = ("#", "窗口标题", "进程", "句柄(HWND)")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected = None            # 选中结果 (hwnd, title, exe)
        self._windows = []              # 当前列表数据源 [(hwnd, title, exe), ...]
        self._build_ui()
        self.refresh()

    # ═══════════════════════════════════════════════════════════════
    #  界面构建
    # ═══════════════════════════════════════════════════════════════
    def _build_ui(self):
        self.setWindowTitle("选择游戏窗口")
        self.resize(620, 460)
        self.setMinimumSize(480, 320)
        self.setStyleSheet(QSS_PICKER)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        title = QLabel("请选择要绑定的游戏窗口")
        title.setStyleSheet("font-size:12pt; font-weight:bold; color:#2563eb;")
        root.addWidget(title)
        hint = QLabel("在列表中单击选中目标窗口，双击或点【确定】完成绑定。列表已排除本程序自身窗口。")
        hint.setObjectName("hint")
        root.addWidget(hint)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.doubleClicked.connect(self._on_double_clicked)
        root.addWidget(self.table, 1)

        h = QHBoxLayout()
        btn_refresh = QPushButton("刷新列表")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.clicked.connect(self.refresh)
        h.addWidget(btn_refresh)
        h.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        h.addWidget(btn_cancel)
        btn_ok = QPushButton("确定")
        btn_ok.setObjectName("accent")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.clicked.connect(self._on_ok)
        h.addWidget(btn_ok)
        root.addLayout(h)

    # ═══════════════════════════════════════════════════════════════
    #  数据
    # ═══════════════════════════════════════════════════════════════
    @staticmethod
    def format_hwnd(hwnd):
        """句柄格式化为十六进制显示（纯逻辑，可单测）。"""
        try:
            return f"0x{int(hwnd):X}"
        except (TypeError, ValueError):
            return str(hwnd)

    def refresh(self):
        """重新枚举当前所有可见窗口并铺表（调用 drive 层封装函数）。"""
        from drive.win_capture import list_all_windows
        self._windows = list_all_windows(include_self=False)
        self.table.setRowCount(0)
        for idx, (hwnd, title, exe) in enumerate(self._windows):
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(str(idx + 1)))
            self.table.setItem(r, 1, QTableWidgetItem(title))
            self.table.setItem(r, 2, QTableWidgetItem(exe or "-"))
            self.table.setItem(r, 3, QTableWidgetItem(self.format_hwnd(hwnd)))
        if self._windows:
            self.table.selectRow(0)
        return len(self._windows)

    def _current_selection(self):
        """返回当前选中行对应的 (hwnd, title, exe)；无有效选中返回 None。"""
        row = self.table.currentRow()
        if row < 0 or row >= len(self._windows):
            return None
        return self._windows[row]

    def _on_ok(self):
        sel = self._current_selection()
        if sel is None:
            return None
        self.selected = sel
        self.accept()
        return sel

    def _on_double_clicked(self, _index):
        self._on_ok()


def pick_window(parent=None):
    """便捷接口：弹出窗口选择弹窗，返回 (hwnd, title, exe)，取消返回 None。"""
    dlg = WindowPickerDialog(parent)
    if dlg.exec_() == QDialog.Accepted:
        return dlg.selected
    return None


if __name__ == "__main__":
    import sys
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    result = pick_window()
    print("选中:", result)
