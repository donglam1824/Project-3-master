from typing import Optional, Generator
from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, Session, scoped_session
from sqlalchemy.pool import QueuePool
import redis
from redis import Redis, ConnectionPool
import chromadb
from chromadb.config import Settings
import logging

from database.config import DatabaseConfig
from database.models import Base as PostgresBase
from database.timescale_models import Base as TimescaleBase

logger = logging.getLogger(__name__)


class DatabaseManager:
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self.config = DatabaseConfig()
        
        # PostgreSQL
        self._postgres_engine = None
        self._postgres_session_factory = None
        
        # TimescaleDB
        self._timescale_engine = None
        self._timescale_session_factory = None
        
        # Redis
        self._redis_pool = None
        self._redis_client = None
        
        # ChromaDB
        self._chroma_client = None
        
        self._initialized = True

    
    def init_postgres(self):

        if self._postgres_engine:
            logger.info("PostgreSQL already initialized")
            return
        
        try:
            self._postgres_engine = create_engine(
                self.config.get_postgres_url(),
                poolclass=QueuePool,
                pool_size=self.config.POOL_SIZE,
                max_overflow=self.config.MAX_OVERFLOW,
                pool_timeout=self.config.POOL_TIMEOUT,
                pool_recycle=self.config.POOL_RECYCLE,
                echo=self.config.DEBUG_SQL,
            )
            
            # Set query timeout
            @event.listens_for(self._postgres_engine, "connect")
            def set_timeout(dbapi_conn, connection_record):
                cursor = dbapi_conn.cursor()
                cursor.execute(f"SET statement_timeout = {self.config.QUERY_TIMEOUT * 1000}")
                cursor.close()
            
            self._postgres_session_factory = scoped_session(
                sessionmaker(
                    bind=self._postgres_engine,
                    autocommit=False,
                    autoflush=False,
                )
            )
            
            logger.info("PostgreSQL initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize PostgreSQL: {e}")
            raise
    
    def create_postgres_tables(self):

        if not self._postgres_engine:
            self.init_postgres()
        
        try:
            PostgresBase.metadata.create_all(bind=self._postgres_engine)
            logger.info("PostgreSQL tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create PostgreSQL tables: {e}")
            raise
    
    @contextmanager
    def get_postgres_session(self) -> Generator[Session, None, None]:

        if not self._postgres_session_factory:
            self.init_postgres()
        
        session = self._postgres_session_factory()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"PostgreSQL session error: {e}")
            raise
        finally:
            session.close()
    
    def get_postgres_engine(self):

        if not self._postgres_engine:
            self.init_postgres()
        return self._postgres_engine
    

    
    def init_timescale(self):

        if self._timescale_engine:
            logger.info("TimescaleDB already initialized")
            return
        
        try:
            self._timescale_engine = create_engine(
                self.config.get_timescale_url(),
                poolclass=QueuePool,
                pool_size=self.config.POOL_SIZE,
                max_overflow=self.config.MAX_OVERFLOW,
                pool_timeout=self.config.POOL_TIMEOUT,
                pool_recycle=self.config.POOL_RECYCLE,
                echo=self.config.DEBUG_SQL,
            )
            
            self._timescale_session_factory = scoped_session(
                sessionmaker(
                    bind=self._timescale_engine,
                    autocommit=False,
                    autoflush=False,
                )
            )
            
            logger.info("TimescaleDB initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize TimescaleDB: {e}")
            raise
    
    def create_timescale_tables(self):
        if not self._timescale_engine:
            self.init_timescale()
        
        try:
            # Create tables
            TimescaleBase.metadata.create_all(bind=self._timescale_engine)
            
            # Create hypertable
            with self._timescale_session_factory() as session:
                try:
                    session.execute("""
                        SELECT create_hypertable('price_history', 'timestamp',
                                                 chunk_time_interval => INTERVAL '7 days',
                                                 if_not_exists => TRUE);
                    """)
                    session.commit()
                    logger.info("TimescaleDB hypertable created successfully")
                except Exception as e:
                    logger.warning(f"Hypertable may already exist: {e}")
            
        except Exception as e:
            logger.error(f"Failed to create TimescaleDB tables: {e}")
            raise
    
    @contextmanager
    def get_timescale_session(self) -> Generator[Session, None, None]:
        if not self._timescale_session_factory:
            self.init_timescale()
        
        session = self._timescale_session_factory()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"TimescaleDB session error: {e}")
            raise
        finally:
            session.close()
    
    def get_timescale_engine(self):
        if not self._timescale_engine:
            self.init_timescale()
        return self._timescale_engine
    
    
    def init_redis(self):
        if self._redis_client:
            logger.info("Redis already initialized")
            return
        
        try:
            self._redis_pool = ConnectionPool(
                host=self.config.REDIS_HOST,
                port=self.config.REDIS_PORT,
                db=self.config.REDIS_DB,
                password=self.config.REDIS_PASSWORD,
                decode_responses=self.config.REDIS_DECODE_RESPONSES,
                max_connections=self.config.POOL_SIZE,
            )
            
            self._redis_client = Redis(connection_pool=self._redis_pool)
            
            # Test connection
            self._redis_client.ping()
            
            logger.info("Redis initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Redis: {e}")
            raise
    
    def get_redis(self) -> Redis:
        if not self._redis_client:
            self.init_redis()
        return self._redis_client
    
    
    def init_chroma(self):
        if self._chroma_client:
            logger.info("ChromaDB already initialized")
            return
        
        try:
            # Use persistent client
            self._chroma_client = chromadb.PersistentClient(
                path=self.config.CHROMA_PERSIST_DIR,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=False,
                )
            )
            
            logger.info("ChromaDB initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            raise
    
    def get_chroma_client(self):
        
        if not self._chroma_client:
            self.init_chroma()
        return self._chroma_client
    
    def get_chroma_collection(self, collection_name: Optional[str] = None):
        
        if not self._chroma_client:
            self.init_chroma()
        
        name = collection_name or self.config.CHROMA_COLLECTION_NAME
        return self._chroma_client.get_or_create_collection(name=name)
    
    
    def initialize_all(self):

        logger.info("Initializing all database connections...")
        self.init_postgres()
        self.init_timescale()
        self.init_redis()
        self.init_chroma()
        logger.info("All databases initialized")
    
    def create_all_tables(self):
        
        logger.info("Creating all database tables...")
        self.create_postgres_tables()
        self.create_timescale_tables()
        logger.info("All tables created")
    
    def close_all(self):
        
        logger.info("Closing all database connections...")
        
        if self._postgres_engine:
            self._postgres_engine.dispose()
            logger.info("PostgreSQL closed")
        
        if self._timescale_engine:
            self._timescale_engine.dispose()
            logger.info("TimescaleDB closed")
        
        if self._redis_client:
            self._redis_client.close()
            logger.info("Redis closed")
        
        # ChromaDB doesn't need explicit close
        
        logger.info("All connections closed")


# Global instance
db_manager = DatabaseManager()


# Convenience functions
def get_postgres_session():
    return db_manager.get_postgres_session()


def get_timescale_session():
    return db_manager.get_timescale_session()


def get_redis():
    return db_manager.get_redis()


def get_chroma_collection(name: Optional[str] = None):
    return db_manager.get_chroma_collection(name)
