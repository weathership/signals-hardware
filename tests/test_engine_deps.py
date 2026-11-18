"""The shared lattice engine and its runtime floor are installed."""

from importlib.metadata import version

import grpc
import signals_engine
from grpc_reflection.v1alpha import reflection


PROTOCOL_SHA = "09e234abc4629a4b36e559e4ee9de2b51cf9ec2f"


def test_protocol_pin_matches_signals_trunk():
    root = signals_engine.proto_root()
    assert signals_engine.PROTOCOL_SHA == PROTOCOL_SHA
    assert (root / "zndx" / "engine" / "v1" / "engine.proto").is_file()
    assert (root / "inference" / "open_inference_grpc.proto").is_file()
    assert reflection.SERVICE_NAME


def test_runtime_floor():
    grpc_version = tuple(int(part) for part in grpc.__version__.split(".")[:2])
    assert grpc_version >= (1, 84)
    major, minor, *_rest = (int(part) for part in version("protobuf").split("."))
    assert (major, minor) >= (7, 35)
    assert major < 8
    assert version("signals-engine")
