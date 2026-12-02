"""Async PostgreSQL connection pool for AegisRAG."""

import asyncpg


async def create_db_pool(database_url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(dsn=database_url, min_size=2, max_size=15, command_timeout=5.0)
