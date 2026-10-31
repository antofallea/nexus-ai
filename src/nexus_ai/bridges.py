"""Optional stdio MCP and loopback gRPC adapters to a running HTTP gateway."""

import json
import os
import secrets
from concurrent.futures import ThreadPoolExecutor

import httpx

from .sdk import Nexus


def mcp_server():
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("NEXUS AI")

    @mcp.tool()
    def plan(prompt: str, quality: float = 0.75, local_only: bool = True) -> dict:
        """Estimate resources without calling a model."""
        with Nexus() as client:
            return client.plan(prompt, quality=quality, local_only=local_only)

    @mcp.tool()
    def chat(
        prompt: str, quality: float = 0.75, local_only: bool = True, memory: bool = False
    ) -> dict:
        """Run inference. Disabling local_only permits configured cloud providers."""
        with Nexus() as client:
            return client.chat(prompt, quality=quality, local_only=local_only, memory=memory)

    @mcp.tool()
    def remember(key: str, text: str, source: str) -> dict:
        """Write evidence to this trusted workspace. Only write with user permission."""
        with Nexus() as client:
            return client.remember(key, text, source)

    return mcp


def grpc_server(port: int):
    import grpc
    from google.protobuf.wrappers_pb2 import StringValue

    key = os.environ.get("NEXUS_API_KEY")
    if not key:
        raise RuntimeError("gRPC requires NEXUS_API_KEY")
    server = grpc.server(ThreadPoolExecutor(max_workers=8))

    def handler(path):
        def call(req, context):
            auth = dict(context.invocation_metadata()).get("authorization", "")
            if not secrets.compare_digest(auth.encode(), ("Bearer " + key).encode()):
                context.abort(grpc.StatusCode.UNAUTHENTICATED, "bearer key required")
            try:
                with Nexus() as client:
                    result = client.request(path, json.loads(req.value))
                return StringValue(value=json.dumps(result))
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 422:
                    context.abort(grpc.StatusCode.INVALID_ARGUMENT, "request rejected")
                context.abort(grpc.StatusCode.UNAVAILABLE, "gateway error")
            except httpx.HTTPError:
                context.abort(grpc.StatusCode.UNAVAILABLE, "gateway offline")
            except ValueError:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "invalid JSON")

        return grpc.unary_unary_rpc_method_handler(
            call,
            request_deserializer=StringValue.FromString,
            response_serializer=StringValue.SerializeToString,
        )

    methods = {"Plan": handler("plan"), "Chat": handler("chat/completions")}
    server.add_generic_rpc_handlers(
        (grpc.method_handlers_generic_handler("nexus.v1.Gateway", methods),)
    )
    actual = server.add_insecure_port(f"127.0.0.1:{port}")
    return server, actual
