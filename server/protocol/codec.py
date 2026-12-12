import json
import logging

from server.protocol.messages import MsgAttrSchemaByHeader, MsgFieldsByType, MsgHeader, MsgType
from server.protocol.types import ProtocolError

logger = logging.getLogger(__name__)

ALLOWED_MSG_TYPES = [MsgType.JOIN, MsgType.JOIN_ACK, MsgType.JOIN_REJECT, MsgType.LEAVE, MsgType.MOVE, MsgType.PING, MsgType.PONG, MsgType.STATE]

def validate_json_fields(json_payload) -> None:
    if not type(json_payload) is dict:
        raise ProtocolError(f"Payload is of type {type(json_payload)} instead of 'dict'.")
    try:
        for key, value in json_payload.items():
            try:
                expected_type = MsgAttrSchemaByHeader[key].msg_type
                if not type(value) is expected_type:
                    raise ProtocolError(f"Message attribute '{key}' has incorrect value. Expected '{type(expected_type)}', received '{type(value)}'.")
            except KeyError:
                logger.info(f"Unknown attribute '{key}' has been detected. Ignoring.")
                pass

        type_attr: MsgType = json_payload[MsgHeader.MsgType]
        if type_attr not in ALLOWED_MSG_TYPES:
            raise ProtocolError(f"Message type '{type_attr}' is not valid.") 

        required_headers = [item.header for item in MsgFieldsByType[type_attr]]
        if not all(header in json_payload.keys() for header in required_headers):
            raise ProtocolError(f"Message is missing required headers for message type {type_attr}")

    except KeyError as e:
        raise ProtocolError(f"Message is missing required attribute '{str(e)}'.")

def encode_message(json_payload: dict) -> bytes:
    validate_json_fields(json_payload)
    return json.dumps(json_payload).encode("utf-8")

def decode_message(payload: bytes) -> dict:
    try:
        json_payload = json.loads(payload) 
        validate_json_fields(json_payload)
        return json_payload 
    except json.JSONDecodeError:
        raise Exception("Failed to decode json") 