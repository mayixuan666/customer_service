import uvicorn

from yxm.conf.config import settings
if __name__ == "__main__":
    uvicorn.run(app="yxm.api.routers.app:app",
                host=settings.app_host,
                port=settings.app_port,
                reload=False)
