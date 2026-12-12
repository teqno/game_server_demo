import asyncio
import json
import struct

async def main():
    reader, writer = await asyncio.open_connection('127.0.0.1', 8000)

    # Send
    payload = json.dumps({"msg_type":"move","seq":123,"dx":0,"dy":1, "extra": "hi"}).encode("utf-8")
    writer.write(struct.pack('>I', len(payload)) + payload)
    await writer.drain()

    # Receive
    header = await reader.readexactly(4)
    n = struct.unpack('>I', header)[0]
    data = await reader.readexactly(n)

    print(data)
    writer.close()
    await writer.wait_closed()

asyncio.run(main())
