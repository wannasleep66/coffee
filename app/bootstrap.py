from app.core.server import setup_server


async def bootstrap() -> None:
    server = setup_server(resume_simulations=True)
    await server.serve()
