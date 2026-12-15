import json
import socket
import threading
import time

import grpc
import httpx
import pytest
import uvicorn
from google.protobuf.wrappers_pb2 import StringValue

from nexus_ai.api import create_app
from nexus_ai.bridges import grpc_server, mcp_server
from nexus_ai.sdk import Nexus


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setenv("NEXUS_API_KEY", "test")
    monkeypatch.delenv("NEXUS_CONFIG", raising=False)
    monkeypatch.delenv("NEXUS_STATE", raising=False)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    monkeypatch.setenv("NEXUS_URL", "http://127.0.0.1:" + str(sock.getsockname()[1]))
    server = uvicorn.Server(uvicorn.Config(create_app(), log_level="error", ws="none"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        assert server.started
        yield
    finally:
        server.should_exit = True
        thread.join(timeout=3)
        sock.close()


def test_sdk(gateway):
    with Nexus() as client:
        assert client.plan("1+2")["task"] == "math"
        assert client.chat("1+2")["choices"][0]["message"]["content"] == "3"
        assert client.remember("test", "some text", "test")["key"] == "test"
    with Nexus(key="wrong") as client, pytest.raises(httpx.HTTPStatusError):
        client.plan("hello")


async def test_mcp(gateway):
    mcp = mcp_server()
    assert {t.name for t in await mcp.list_tools()} == {"chat", "plan", "remember"}
    result = await mcp.call_tool("plan", {"prompt": "2*2"})
    assert "swift" in str(result)


def test_grpc(gateway):
    server, port = grpc_server(0)
    server.start()
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            call = channel.unary_unary(
                "/nexus.v1.Gateway/Chat",
                request_serializer=StringValue.SerializeToString,
                response_deserializer=StringValue.FromString,
            )
            req = StringValue(value=json.dumps({"messages": [{"role": "user", "content": "3+3"}]}))
            with pytest.raises(grpc.RpcError) as err:
                call(req, timeout=5)
            assert err.value.code() == grpc.StatusCode.UNAUTHENTICATED
            result = call(req, metadata=(("authorization", "Bearer test"),), timeout=5)
            assert json.loads(result.value)["choices"][0]["message"]["content"] == "6"
    finally:
        server.stop(0).wait()


async def test_mcp_stdio_roundtrip(gateway):
    import os
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    options = StdioServerParameters(
        command=sys.executable,
        args=["-m", "nexus_ai.cli", "mcp"],
        env={"NEXUS_API_KEY": "test", "NEXUS_URL": os.environ["NEXUS_URL"]},
    )
    async with stdio_client(options) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        result = await session.call_tool("chat", {"prompt": "8*7"})
        assert not result.isError
        assert json.loads(result.content[0].text)["choices"][0]["message"]["content"] == "56"
