#(©)Codexbotz
#@iryme





from aiohttp import web
from .route import routes
from dashboard_api import routes as api_routes


async def web_server():
    web_app = web.Application(client_max_size=30000000)
    web_app.add_routes(routes)
    web_app.add_routes(api_routes)
    # Serve the dashboard SPA statically
    web_app.router.add_static("/admin/", "./dashboard", show_index=True)
    return web_app
