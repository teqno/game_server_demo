import asyncio

from .config import SERVER_HOST, SERVER_PORT
from .net.server import main
from .utils.logging import setup_logging

def run() -> None:
    setup_logging()
    asyncio.run(main(SERVER_HOST, SERVER_PORT))

if __name__ == "__main__":
    run()
