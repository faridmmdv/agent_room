import socket
import unittest

from scripts.free_port import free_port


class FreePortTests(unittest.TestCase):
    def test_skips_a_port_that_already_has_a_server(self):
        with socket.socket() as old:
            old.bind(("127.0.0.1", 0))
            old.listen()
            taken = old.getsockname()[1]
            self.assertNotEqual(free_port(taken), taken)
