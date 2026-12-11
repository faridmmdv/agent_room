"""Prints the first free port, starting at 8200."""
import socket


def free_port(first=8200, tries=50):
    for port in range(first, first + tries):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                continue  # something is already listening here
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise SystemExit("No free port found. Restart the computer and try again.")


if __name__ == "__main__":
    print(free_port())
