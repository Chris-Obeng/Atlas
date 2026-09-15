import asyncio
import logging
import os
from contextlib import asynccontextmanager

if os.name == "nt":
    # psycopg's async implementation requires SelectorEventLoop on Windows.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore, PoolConfig
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.api.v1.router import router as v1_router
from app.core.config import settings
from app.core.database import create_db_and_tables
from app.deepagent import agent as agent_module

logger = logging.getLogger(__name__)


async def async_check_connection(conn: AsyncConnection) -> None:
    """Validate pooled connections before handing them to LangGraph."""
    await conn.execute("SELECT 1")


@asynccontextmanager
async def checkpointer_context(conn_string: str):
    pool = AsyncConnectionPool(
        conn_string,
        min_size=1,
        max_size=10,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        check=async_check_connection,
        max_lifetime=1800,
        max_idle=600,
        reconnect_timeout=30,
        open=False,
    )
    await pool.open()
    try:
        checkpointer = AsyncPostgresSaver(conn=pool)
        await checkpointer.setup()
        yield checkpointer
    finally:
        await pool.close()


@asynccontextmanager
async def store_context(conn_string: str):
    async with AsyncPostgresStore.from_conn_string(
        conn_string,
        pool_config=PoolConfig(
            min_size=1,
            max_size=10,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
            },
            max_lifetime=1800,
            max_idle=600,
            reconnect_timeout=30,
        ),
    ) as store:
        await store.setup()
        yield store


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize resources on startup, cleanup on shutdown."""
    logger.info("Starting Atlas AI Agent...")
    
    try:
        create_db_and_tables()
        logger.info("SQLModel tables created")

        conn_string = settings.postgres_dsn

        async with checkpointer_context(conn_string) as checkpointer:
            logger.info("AsyncPostgresSaver initialized")

            async with store_context(conn_string) as store:
                logger.info("AsyncPostgresStore initialized")

                agent_module.agent = agent_module.create_agent(checkpointer, store)
                logger.info("Agent initialized successfully")

                try:
                    yield
                finally:
                    agent_module.agent = None

    except Exception as e:
        agent_module.agent = None
        logger.error("Failed to initialize agent: %s", e)
        raise
    
    logger.info("Shutting down Atlas AI Agent...")


app = FastAPI(
    title="Atlas AI Agent",
    description=(
        "AI agent backend powered by LangChain Deep Agents and FastAPI. "
        "Supports SSE streaming, Postgres persistence, and E2B Computer Use."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Type", "Cache-Control", "X-Accel-Buffering"],
)

app.include_router(v1_router)


@app.get("/health", tags=["health"])
async def health():
    return {"status": "healthy"}


@app.get("/", tags=["health"])
async def root() -> dict:
    return {
        "name": "Atlas AI Agent API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
