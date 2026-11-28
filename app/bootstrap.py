from app.core.server import setup_server


async def bootstrap() -> None:
    server = setup_server()
    await server.serve()
