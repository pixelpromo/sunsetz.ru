from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config.settings import get_settings

settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def init_database() -> None:
    from app.database.models import Base
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
