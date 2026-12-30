import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

import rnpanel.pages as pages


class TestParseIps(unittest.TestCase):
    def test_single_ip_from_ip_addr(self):
        out = "2: enp1s0    inet 192.168.1.50/24 brd 192.168.1.255 scope global dynamic enp1s0\n"
        self.assertEqual(pages._parse_ips(out, "192.168.1.50"), ["192.168.1.50"])

    def test_multiple_ips_primary_first_and_deduplicated(self):
        out = (
            "2: enp1s0    inet 10.0.0.5/24 brd 10.0.0.255 scope global enp1s0\n"
            "3: enp2s0    inet 192.168.1.50/24 brd 192.168.1.255 scope global enp2s0\n"
            "4: enp2s0    inet 10.0.0.5/24 scope global enp2s0\n"
        )
        self.assertEqual(pages._parse_ips(out, "192.168.1.50"),
                         ["192.168.1.50", "10.0.0.5"])

    def test_empty_falls_back_to_no_ip(self):
        self.assertEqual(pages._parse_ips("", "no-ip"), ["no-ip"])
        self.assertEqual(pages._parse_ips("", None), ["no-ip"])

    def test_skips_docker_and_container_bridges_keeps_real_bridges(self):
        out = (
            "4: enp3s0f0    inet 192.168.1.3/24 brd 192.168.1.255 scope global enp3s0f0\n"
            "6: br-ea7f56e7590f    inet 172.16.1.1/24 brd 172.16.1.255 scope global br-ea7f56e7590f\n"
            "9: docker0    inet 172.16.0.1/24 brd 172.16.0.255 scope global docker0\n"
            "10: br0    inet 10.0.0.3/24 scope global br0\n"
            "11: tailscale0    inet 100.64.0.1/32 scope global tailscale0\n"
            "12: veth1234abcd    inet 172.17.0.2/16 scope global veth1234abcd\n"
        )
        self.assertEqual(
            pages._parse_ips(out, "192.168.1.3"),
            ["192.168.1.3", "10.0.0.3", "100.64.0.1"],
        )


class TestPageHost(unittest.TestCase):
    def setUp(self):
        self._orig_ips = pages._ips
        self._orig_host = pages.socket.gethostname

    def tearDown(self):
        pages._ips = self._orig_ips
        pages.socket.gethostname = self._orig_host

    def test_single_ip_keeps_original_format(self):
        pages.socket.gethostname = lambda: "truenas"
        pages._ips = lambda: ["192.168.1.50"]
        self.assertEqual(pages.page_host(0), ("truenas", "192.168.1.50"))
        self.assertEqual(pages.page_host(5), ("truenas", "192.168.1.50"))

    def test_multiple_ips_cycle_and_truncate_hostname(self):
        pages.socket.gethostname = lambda: "readynas-626x"
        pages._ips = lambda: ["192.168.1.50", "10.0.0.5"]
        l1, l2 = pages.page_host(0)
        self.assertEqual((l1, l2), ("readynas 1/2", "192.168.1.50"))
        self.assertLessEqual(len(l1), 12)
        self.assertEqual(pages.page_host(1), ("readynas 2/2", "10.0.0.5"))
        self.assertEqual(pages.page_host(2), ("readynas 1/2", "192.168.1.50"))
        self.assertEqual(pages.page_host(-1), ("readynas 2/2", "10.0.0.5"))

    def test_has_sub_flag(self):
        self.assertTrue(getattr(pages.page_host, "has_sub", False))


class TestParsePools(unittest.TestCase):
    def test_boot_pool_moved_last(self):
        out = (
            "boot-pool\tONLINE\t12%\n"
            "Data\tONLINE\t45%\n"
            "Backup\tDEGRADED\t80%\n"
        )
        self.assertEqual(
            pages._parse_pools(out),
            [("Data", "ONLINE", "45%"),
             ("Backup", "DEGRADED", "80%"),
             ("boot-pool", "ONLINE", "12%")],
        )

    def test_boot_pool_alone(self):
        self.assertEqual(pages._parse_pools("boot-pool\tONLINE\t12%\n"),
                         [("boot-pool", "ONLINE", "12%")])

    def test_empty_output(self):
        self.assertEqual(pages._parse_pools(""), [])


class TestPagePool(unittest.TestCase):
    def setUp(self):
        self._orig_sh = pages._sh

    def tearDown(self):
        pages._sh = self._orig_sh

    def test_no_pools(self):
        pages._sh = lambda cmd: ""
        self.assertEqual(pages.page_pool(0), ("Pool", "n/a"))

    def test_single_pool_keeps_original_format(self):
        pages._sh = lambda cmd: "Data\tONLINE\t42%\n"
        self.assertEqual(pages.page_pool(0), ("Pool Data", "ONLINE 42%"))

    def test_multiple_pools_data_first_and_cycle(self):
        pages._sh = lambda cmd: "boot-pool\tONLINE\t10%\nData\tONLINE\t42%\n"
        l1, l2 = pages.page_pool(0)
        self.assertEqual((l1, l2), ("Data 1/2", "ONLINE 42%"))
        self.assertLessEqual(len(l1), 12)
        l1b, l2b = pages.page_pool(1)
        self.assertEqual((l1b, l2b), ("boot-poo 2/2", "ONLINE 10%"))
        self.assertLessEqual(len(l1b), 12)
        self.assertEqual(pages.page_pool(-1), ("boot-poo 2/2", "ONLINE 10%"))
        self.assertEqual(pages.page_pool(2), ("Data 1/2", "ONLINE 42%"))

    def test_has_sub_flags(self):
        self.assertTrue(getattr(pages.page_pool, "has_sub", False))
        self.assertFalse(getattr(pages.page_temp, "has_sub", False))
        self.assertFalse(getattr(pages.page_uptime, "has_sub", False))


if __name__ == "__main__":
    unittest.main()
