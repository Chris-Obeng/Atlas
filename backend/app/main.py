import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore

from app.api.v1.router import router as v1_router
from app.core.config import settings
from app.core.database import create_db_and_tables
from app.deepagent import agent as agent_module

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize resources on startup, cleanup on shutdown."""
    logger.info("Starting Atlas AI Agent...")
    
    create_db_and_tables()
    logger.info("SQLModel tables created")
    
    try:
        conn_string = settings.postgres_dsn

        async with AsyncPostgresSaver.from_conn_string(conn_string) as checkpointer:
            await checkpointer.setup()
            logger.info("AsyncPostgresSaver initialized")

            async with AsyncPostgresStore.from_conn_string(conn_string) as store:
                await store.setup()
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
