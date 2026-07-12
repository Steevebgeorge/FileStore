from aiohttp import web

routes = web.RouteTableDef()

@routes.get("/", allow_head=True)
async def root_route_handler(request):
    return web.json_response("Codeflix FileStore")

@routes.get("/admin")
async def admin_redirect_handler(request):
    raise web.HTTPFound("/admin/index.html")
