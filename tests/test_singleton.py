import unittest
from types import SimpleNamespace
from unittest import mock

from app import singleton

NETSTAT = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1100
  TCP    127.0.0.1:8000         0.0.0.0:0              LISTENING       42260
  TCP    127.0.0.1:8000         127.0.0.1:55001        ESTABLISHED     42260
  TCP    127.0.0.1:18000        0.0.0.0:0              LISTENING       999
  TCP    [::1]:8000             [::]:0                 LISTENING       777
"""


class ListenerTests(unittest.TestCase):
    def test_finds_only_listeners_on_exactly_that_port(self) -> None:
        with mock.patch.object(singleton.sys, "platform", "win32"), mock.patch.object(
            singleton.subprocess, "run", return_value=SimpleNamespace(stdout=NETSTAT)
        ):
            self.assertEqual(singleton.listener_pids(8000), {42260, 777})
            self.assertEqual(singleton.listener_pids(18000), {999})
            self.assertEqual(singleton.listener_pids(9), set())

    def test_free_port_does_nothing(self) -> None:
        with mock.patch.object(singleton, "listener_pids", return_value=set()), mock.patch.object(singleton, "is_doogee_server") as probe:
            singleton.replace_running_server("127.0.0.1", 8000)
        probe.assert_not_called()

    def test_foreign_program_is_never_stopped(self) -> None:
        with mock.patch.object(singleton, "listener_pids", return_value={4242}), mock.patch.object(
            singleton, "is_doogee_server", return_value=False
        ), mock.patch.object(singleton.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                singleton.replace_running_server("127.0.0.1", 8000)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
