import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))
sys.path.insert(0, _HERE)

from rnpanel.models import detect_model


class TestDetectModel(unittest.TestCase):
    def setUp(self):
        self._old_env = os.environ.get("RN_MODEL")

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop("RN_MODEL", None)
        else:
            os.environ["RN_MODEL"] = self._old_env

    def test_env_override_rn426(self):
        os.environ["RN_MODEL"] = "rn426"
        self.assertEqual(detect_model(), "rn426")

    def test_env_override_rnx26(self):
        os.environ["RN_MODEL"] = "rnx26"
        self.assertEqual(detect_model(), "rnx26")

    def test_env_override_rn316(self):
        os.environ["RN_MODEL"] = "rn316"
        self.assertEqual(detect_model(), "rn316")

    def test_env_override_unknown_exits(self):
        os.environ["RN_MODEL"] = "bogus"
        with self.assertRaises(SystemExit):
            detect_model()

    def test_cpuinfo_denverton_selects_rn426(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: "model name\t: Intel(R) Atom(TM) CPU C3538 @ 2.10GHz\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo), "rn426")

    def test_dmi_526x_selects_rnx26(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: "ReadyNAS 526X\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi), "rnx26")

    def test_dmi_626x_selects_rnx26(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: "ReadyNAS 626X\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi), "rnx26")

    def test_dmi_528x_selects_rnx26(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: "ReadyNAS 528X\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi), "rnx26")

    def test_dmi_628x_selects_rnx26(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: "ReadyNAS 628X\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi), "rnx26")

    def test_dmi_316_selects_rn316(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: "ReadyNAS 316\n"
        self.assertEqual(detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi), "rn316")

    def test_unknown_hardware_exits(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: "model name\t: Some Other CPU\n"
        dmi = lambda: "Some Other Box\n"
        with self.assertRaises(SystemExit):
            detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi)

    def test_missing_files_exit_not_crash(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: (_ for _ in ()).throw(OSError())
        dmi = lambda: (_ for _ in ()).throw(OSError())
        with self.assertRaises(SystemExit):
            detect_model(cpuinfo_reader=cpuinfo, dmi_reader=dmi)

    @staticmethod
    def _c3000():
        return "model name\t: Intel(R) Atom(TM) CPU C3538 @ 2.10GHz\n"

    @staticmethod
    def _c3338():
        return "model name\t: Intel(R) Atom(TM) CPU C3338 @ 1.50GHz\n"

    def test_rn422_rn424_aliases_select_rn422_4(self):
        os.environ.pop("RN_MODEL", None)
        for name in ("ReadyNAS 422", "RN422", "ReadyNAS 424", "RN424"):
            self.assertEqual(
                detect_model(cpuinfo_reader=self._c3338, dmi_reader=lambda n=name: n + "\n"),
                "rn422_4", name)

    def test_rn422_rn424_alias_needs_c3xxx_cpu(self):
        os.environ.pop("RN_MODEL", None)
        cpuinfo = lambda: "model name\t: Some Other CPU\n"
        with self.assertRaises(SystemExit) as cm:
            detect_model(cpuinfo_reader=cpuinfo, dmi_reader=lambda: "ReadyNAS 424\n")
        msg = str(cm.exception)
        self.assertIn("ReadyNAS 424", msg)
        self.assertIn("Some Other CPU", msg)

    def test_rn422_rn424_near_misses_refused(self):
        os.environ.pop("RN_MODEL", None)
        for name in ("RN-422", "readynas 422", "RN424D", "ReadyNAS RN424"):
            with self.assertRaises(SystemExit, msg=name) as cm:
                detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda n=name: n + "\n")
            msg = str(cm.exception)
            self.assertIn("rn422_4", msg)
            self.assertIn("issue #11", msg)
            self.assertIn("NOT", msg)

    def test_rn_model_rn422_4_override(self):
        os.environ["RN_MODEL"] = "rn422_4"
        self.assertEqual(detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda: "RN424D\n"),
                         "rn422_4")

    def test_unknown_hardware_message_lists_rn422_4(self):
        os.environ.pop("RN_MODEL", None)
        with self.assertRaises(SystemExit) as cm:
            detect_model(cpuinfo_reader=lambda: "model name\t: X\n", dmi_reader=lambda: "Box\n")
        self.assertIn("RN_MODEL=rn422_4", str(cm.exception))

    def test_rr23xx_rack_units_refused_on_c3xxx(self):
        os.environ.pop("RN_MODEL", None)
        for name in ("ReadyNAS 2312", "RR2312", "RR2304", "ReadyNAS 2308", "readynas-2304", "RR-2308"):
            with self.assertRaises(SystemExit, msg=name) as cm:
                detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda n=name: n + "\n")
            self.assertIn("NOT", str(cm.exception))

    def test_rr23xx_lookalikes_still_rn426(self):
        os.environ.pop("RN_MODEL", None)
        for name in ("ReadyNAS 2310", "RR23120", "ReadyNAS 426"):
            self.assertEqual(
                detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda n=name: n + "\n"),
                "rn426", name)

    def test_models_have_the_dnv_spec_keys(self):
        from rnpanel.models import MODELS
        for m in ("rn426", "rn422_4"):
            for k in ("pads", "int_pad", "en_can_pulse"):
                self.assertIn(k, MODELS[m], (m, k))

    def test_rn426_rn428_and_lookalikes_still_rn426(self):
        os.environ.pop("RN_MODEL", None)
        for name in ("ReadyNAS 426", "RN426", "ReadyNAS 428", "RN4220", "RN4240", "<unknown>", ""):
            self.assertEqual(
                detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda n=name: n + "\n"),
                "rn426", name)

    def test_rn_model_override_wins_over_rn424_dmi(self):
        os.environ["RN_MODEL"] = "rn426"
        self.assertEqual(
            detect_model(cpuinfo_reader=self._c3000, dmi_reader=lambda: "ReadyNAS 424\n"), "rn426")


if __name__ == "__main__":
    unittest.main()
