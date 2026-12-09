from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).parents[2] / ".env"
# 可以直接声明类型，如果从系统变量中读取则默认是str还需要转换
class Settings(BaseSettings):
    llm_model: str
    llm_base_url: str
    llm_api_key: str

    # 商城 API
    commerce_api_base_url: str

    # 数据库
    database_url: str
    database_url_sync: str

    # 服务器
    app_host: str
    app_port: int
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", env_file_encoding="utf-8")

# 只有第一次从磁盘读，之后从缓存中读,延迟加载（运行速度）
# @lru_cache
# def get_settings():
#     print("get_settings")
#     return Settings()
# settings = get_settings()

# 预加载(启动速度）
settings = Settings()

if __name__ == '__main__':
    # 第一次访问
    print(settings.llm_base_url)
    # 再次访问
    print(settings.llm_base_url)