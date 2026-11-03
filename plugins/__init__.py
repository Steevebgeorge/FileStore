#(©)Codexbotz
#@iryme

import asyncio
from aiohttp import web
from .route import routes
from dashboard_api import routes as api_routes
from dashboard_api.routes import ensure_db_indexes


async def web_server():
    web_app = web.Application(client_max_size=30000000)
    web_app.add_routes(routes)
    web_app.add_routes(api_routes)
    # Serve the dashboard SPA statically
    web_app.router.add_static("/admin/", "./dashboard", show_index=True)

    async def on_app_start(app):
        # Ensure database indexes asynchronously in the background
        asyncio.create_task(ensure_db_indexes())

    web_app.on_startup.append(on_app_start)
    return web_app
