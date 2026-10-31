import argparse


def main():
    parser = argparse.ArgumentParser(description="NEXUS AI")
    cmd = parser.add_subparsers(dest="cmd", required=True)
    http = cmd.add_parser("serve", help="start gateway and optional dashboard")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", default=8000, type=int)
    rpc = cmd.add_parser("grpc", help="start local gRPC bridge")
    rpc.add_argument("--port", default=50051, type=int)
    cmd.add_parser("mcp", help="serve tools over stdio")
    args = parser.parse_args()
    if args.cmd == "serve":
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False)
    elif args.cmd == "mcp":
        from .bridges import mcp_server

        mcp_server().run()
    else:
        from .bridges import grpc_server

        server, _ = grpc_server(args.port)
        server.start()
        server.wait_for_termination()


if __name__ == "__main__":
    main()
