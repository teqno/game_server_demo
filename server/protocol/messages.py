from enum import StrEnum
import typing

class MsgType(StrEnum):
    PING = "ping"
    PONG = "pong"
    JOIN = "join"
    JOIN_ACK = "join_ack"
    JOIN_REJECT = "join_reject"
    MOVE = "move"
    STATE = "state"
    LEAVE = "leave"

class MsgHeader(StrEnum):
    MsgType = "msg_type"
    Name = "name"
    Seq = "seq"
    Dx = "dx"
    Dy = "dy"
    PlayerId = "player_id"
    Tick = "tick"
    World = "world"
    Reason = "reason"
    Players = "players"

class MsgAttrSchemaItem():
    header: MsgHeader
    msg_type: typing.Any

    def __init__(self, header: MsgHeader, msg_type: typing.Any):
        self.header = header
        self.msg_type = msg_type

class Player():
    id: str
    name: str
    x: float
    y: float

MsgAttrSchemaByHeader = {
    MsgHeader.MsgType: MsgAttrSchemaItem(MsgHeader.MsgType, str),
    MsgHeader.Name: MsgAttrSchemaItem(MsgHeader.Name, str),
    MsgHeader.Seq: MsgAttrSchemaItem(MsgHeader.Seq, int),
    MsgHeader.Dx: MsgAttrSchemaItem(MsgHeader.Dx, int),
    MsgHeader.Dy: MsgAttrSchemaItem(MsgHeader.Dy, int),
    MsgHeader.PlayerId: MsgAttrSchemaItem(MsgHeader.PlayerId, str),
    MsgHeader.Tick: MsgAttrSchemaItem(MsgHeader.Tick, int),
    MsgHeader.World: MsgAttrSchemaItem(MsgHeader.World, dict),
    MsgHeader.Reason: MsgAttrSchemaItem(MsgHeader.Reason, str),
    MsgHeader.Players: MsgAttrSchemaItem(MsgHeader.Players, list),
}

base_msg_fields = [MsgAttrSchemaByHeader[MsgHeader.MsgType]]

MsgFieldsByType = {
    MsgType.PING: [*base_msg_fields],
    MsgType.PONG: [*base_msg_fields],
    MsgType.JOIN: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.Name]],
    MsgType.MOVE: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.Seq], MsgAttrSchemaByHeader[MsgHeader.Dx], MsgAttrSchemaByHeader[MsgHeader.Dy]],
    MsgType.JOIN_ACK: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.PlayerId], MsgAttrSchemaByHeader[MsgHeader.Tick], MsgAttrSchemaByHeader[MsgHeader.World]],
    MsgType.JOIN_REJECT: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.Reason]],
    MsgType.STATE: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.Tick], MsgAttrSchemaByHeader[MsgHeader.Players]],
    MsgType.LEAVE: [*base_msg_fields, MsgAttrSchemaByHeader[MsgHeader.PlayerId], MsgAttrSchemaByHeader[MsgHeader.Reason]]
}
