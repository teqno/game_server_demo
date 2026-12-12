# Demo Game Server (Learning Project)

A minimal authoritative multiplayer demo server for real-time 2D movement. Written in Python with only generic stdlib libraries (no ready-made game server frameworks). 

## Goal
Learn modern game server programming fundamentals: authoritative simulation, tick loop, TCP framing, state sync, client sessions.

## Constraints
- No game server libraries (e.g. no socketio, no podsixnet, no engine networking). Only generic libs: socket, asyncio, struct, json, math, dataclasses, logging, typing.
- Python 3.11+ (asyncio)
- TCP first, 20 TPS, bounded 2D plane (800x600)

## Run
```bash
cd demo_game_server
python -m server
```

## Protocol (notes)
- Framing: length-prefixed (4-byte big-endian + JSON payload) — to be defined in Phase 2.
- Messages: JOIN, JOIN_ACK, MOVE, STATE, LEAVE — to be defined in Phase 2.

## Status
Phase 0: scaffold complete.
