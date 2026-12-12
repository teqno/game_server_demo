import asyncio
import logging

from server.protocol.codec import decode_message, encode_message
from server.protocol.messages import MsgHeader, MsgType
from server.protocol.types import ProtocolError

from .framing import encode_length_prefixed, read_length_prefixed

logger = logging.getLogger(__name__)

DEBUG = False

async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    peer = writer.get_extra_info("peername")
    logger.info("Client connected: %s", peer)

    try:
        while True:
            # Read framed message
            msg = await read_length_prefixed(reader)
            logger.debug("Received %d bytes from %s", len(msg), peer)
            if DEBUG:
                # Echo back framed
                writer.write(encode_length_prefixed(msg))
                await writer.drain()
            else:
                json_msg = decode_message(msg)
                logger.info(json_msg)
                msg_type = json_msg.get(MsgHeader.MsgType)
                match msg_type:
                    case MsgType.PING:
                        writer.write(encode_length_prefixed(encode_message({ MsgHeader.MsgType: "pong" })))
                        await writer.drain()
                    case _:
                        raise ProtocolError(f"Unhandled message type {msg_type}.")
    except (asyncio.IncompleteReadError, EOFError):
        # Client closed connection gracefully (or stream ended mid-message)
        logger.info("Client disconnected %s", peer)
    except (BrokenPipeError, ConnectionResetError):
        # Connection lost abruptly
        logger.warning("Connection lost: %s", peer)
    except ProtocolError as e:
        logger.warning(f"Protocol error: {str(e)}")
    except Exception:
        logger.exception("Unexpected error handling client %s:", peer)
    finally:
        # Always clean up
        if not writer.is_closing():
            writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass

async def main(host: str, port: int) -> None:
    server = await asyncio.start_server(
        client_connected_cb=handle_client,
        host=host,
        port=port,
    )
    # Log listening addresses
    sockets = server.sockets or []
    addrs = ", ".join(str(s.getsockname()) for s in sockets)
    logger.info("TCP server listening on %s", addrs)

    async with server:
        await server.serve_forever()
