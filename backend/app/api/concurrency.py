"""Fail fast rather than queue workers behind a long admission or import."""
import asyncio
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import HTTPException, Request
from sqlalchemy import text


def busy():
    return HTTPException(503, detail='系统正在处理其他任务，请稍后重试', headers={'Retry-After': '2'})


@contextmanager
def database_writer(engine):
    if engine.dialect.name == 'sqlite':
        database = engine.url.database
        if not database or database == ':memory:':
            yield
            return
        # Lock a sibling file, NOT the application database: the request's own
        # Session must still be able to commit. Closing releases the OS lock.
        path = str(Path(database).resolve()) + '.writer.sqlite3'
        with closing(sqlite3.connect(path, timeout=0, check_same_thread=False)) as lock:
            try:
                lock.execute('BEGIN IMMEDIATE')
            except sqlite3.OperationalError as exc:
                if (getattr(exc, 'sqlite_errorcode', 0) & 0xFF) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise busy() from exc
                raise
            try:
                yield
            finally:
                lock.rollback()
    else:
        # Separate transaction: service-level commits cannot release this guard.
        with engine.begin() as conn:
            if not conn.scalar(text('SELECT pg_try_advisory_xact_lock(20261221, 16)')):
                raise busy()
            yield


def guard_write(request: Request):
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        yield
        return
    state = request.app.state
    if not state.writer.acquire(blocking=False):
        raise busy()
    try:
        with database_writer(state.db_engine):
            yield
    finally:
        state.writer.release()


async def guard_analysis(request: Request):
    # Admission and accounting run on the event loop. Waiting requests hold
    # neither worker threads nor DB connections. Allow a dashboard's four GETs.
    state = request.app.state
    if state.analysis_pending >= state.settings.analysis_concurrency + 8:
        raise busy()
    state.analysis_pending += 1
    try:
        try:
            await asyncio.wait_for(state.analysis_slots.acquire(), timeout=30)
        except TimeoutError as exc:
            raise busy() from exc
        try:
            yield
        finally:
            state.analysis_slots.release()
    finally:
        state.analysis_pending -= 1
