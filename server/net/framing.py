import logging
import struct
from asyncio import StreamReader

logger = logging.getLogger(__name__)

MAX_MESSAGE_BYTES = 64 * 1024

def encode_length_prefixed(payload: bytes) -> bytes:
    """Encode a byte payload with a 4-byte big-endian length prefix."""
    length = len(payload) 
    header = struct.pack(">I", length)
    return header + payload

async def read_length_prefixed(reader: StreamReader) -> bytes:
    """Read a length-prefixed message from an asyncio StreamReader."""
    # Read exactly 4 bytes for the header
    header = await reader.readexactly(4)
    # Unpack big-endian unsigned int
    (length,) = struct.unpack(">I", header)
    if length > MAX_MESSAGE_BYTES:
        payload = await reader.read()
        logger.info(payload)
        raise Exception("Message size %s exceeds max message size %s", length, MAX_MESSAGE_BYTES)
    # Read exactly 'length' bytes for the payload
    payload = await reader.readexactly(length)
    return payload