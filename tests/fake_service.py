# SPDX-License-Identifier: GPL-2.0-or-later
"""Stand-in for monado-service. The argument is one of: ok, exit, hang.

It finds its socket the way Monado does, under XDG_RUNTIME_DIR, and records its
environment and process id there for the tests to read.
"""

import json
import os
import select
import socket
import sys
import time


def main(mode):
    runtime_dir = os.environ["XDG_RUNTIME_DIR"]
    with open(os.path.join(runtime_dir, "fake_service.json"), "w") as f:
        json.dump({"pid": os.getpid(), "env": dict(os.environ)}, f)

    if mode == "exit":
        print("vulkan init failed")
        return 1
    if mode == "hang":
        time.sleep(30)
        return 1

    # Monado polls stdin and stops when it becomes readable. Registering
    # /dev/null raises, and so does Monado's own start in that case.
    poller = select.epoll()
    poller.register(0, select.EPOLLIN)

    print("fake service is up", flush=True)
    path = os.path.join(runtime_dir, "monado_comp_ipc")
    if os.path.exists(path):
        os.unlink(path)  # as Monado does with a stale socket
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        server.listen()
        poller.poll(30)
    poller.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
