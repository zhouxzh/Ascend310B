import json
import os
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec

import numpy as np

from time_frequency_dashboard.config import Case5Config
from time_frequency_dashboard.controller import Case5Controller
from time_frequency_dashboard.npu import AnalysisResult, NpuStatus
from time_frequency_dashboard.processing import AnalysisWindow
from time_frequency_dashboard.session import SessionWriter


class WindowStatisticsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Case5Config(session_root=Path(folder.name))
        self.controller = Case5Controller(config, Path("unused.om"))
        raw = np.tile([[1., 3.], [-4., 4.]], (1, config.analysis_samples // 2))
        self.window = self.controller.processor._preprocess(
            AnalysisWindow(5, 6, 100, 200, config.sample_rate_hz, raw))
        self.result = AnalysisResult(self.window, None, NpuStatus("test", False, "offline"), 300)

    def test_session_preserves_pre_dc_values(self):
        self.assertEqual(float(self.window.waveforms[0].mean()), 0.)
        session = SessionWriter(self.controller.config, {})
        self.controller._session = session
        try:
            self.controller._accept_result(self.result)
            self.assertEqual(self.controller.snapshot().window_statistics, self.window.statistics)
        finally:
            session.close()
        data = json.loads((session.path / "analysis.jsonl").read_text())
        self.assertEqual((data["first_sequence"], data["last_sequence"]), (5, 6))
        ch1 = data["window_statistics"]["ch1_v"]
        self.assertEqual(ch1["mean"], 2.)
        self.assertAlmostEqual(ch1["rms"], 5 ** 0.5, places=5)
        self.assertEqual(ch1["peak_to_peak"], 2.)
        self.assertEqual(data["window_statistics"]["ch2_a"]["peak_to_peak"], 8.)

    @unittest.skipUnless(find_spec("PySide6"), "requires Qt")
    def test_channel_switch(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from time_frequency_dashboard.ui.hantek_workspace import HantekWorkspace
        app = QApplication.instance() or QApplication([])
        view = HantekWorkspace(self.controller, Path("unused"), False)
        self.addCleanup(view.close)
        self.controller._accept_result(self.result)
        view.render(self.controller.snapshot())
        self.assertIn("均值 2 V", view.statistics_label.text())
        view.set_ch2_visible(True)
        view.set_analysis_channel(1)
        view.render(self.controller.snapshot())
        self.assertIn("峰峰值 8 A", view.statistics_label.text())
        app.processEvents()

    @unittest.skipUnless(find_spec("PySide6"), "requires Qt")
    def test_switch_error_preserves_diagnostic(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from time_frequency_dashboard.ui.sdr_workspace import SdrWorkspace
        app = QApplication.instance() or QApplication([])
        view = SdrWorkspace()
        self.addCleanup(view.close)
        view._render_status({"state": "FAILED", "message": "GeExecutor has not been initialized"})
        self.assertIn("重启仪表盘", view.status_label.text())
        self.assertIn("GeExecutor", view.status_label.toolTip())
        view._render_status({"state": "IDLE", "message": "准备就绪"})
        self.assertNotIn("GeExecutor", view.status_label.toolTip())
        app.processEvents()
