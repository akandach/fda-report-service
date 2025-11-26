"""DuckDB query engine with caching and materialized views."""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import structlog

logger = structlog.get_logger()


class DuckDBEngine:
    """DuckDB query engine for analytical workloads."""

    def __init__(
        self,
        database_path: Optional[Path] = None,
        memory_limit: str = "4GB",
        threads: int = 4,
        read_only: bool = False,
    ):
        """
        Initialize DuckDB engine.

        Args:
            database_path: Path to persistent database (None = in-memory)
            memory_limit: Memory limit for queries
            threads: Number of threads
            read_only: Open in read-only mode
        """
        self.database_path = database_path
        self.memory_limit = memory_limit
        self.threads = threads
        self.read_only = read_only
        self.logger = logger

        # Create connection
        self.conn = self._create_connection()
        self._configure()

    def _create_connection(self) -> duckdb.DuckDBPyConnection:
        """Create DuckDB connection."""
        db_path = str(self.database_path) if self.database_path else ":memory:"

        self.logger.info(
            "creating_connection",
            database=db_path,
            read_only=self.read_only,
        )

        return duckdb.connect(database=db_path, read_only=self.read_only)

    def _configure(self) -> None:
        """Configure DuckDB settings."""
        self.conn.execute(f"SET memory_limit='{self.memory_limit}'")
        self.conn.execute(f"SET threads={self.threads}")
        self.conn.execute("SET enable_object_cache=true")
        self.conn.execute("SET enable_http_metadata_cache=true")

        self.logger.info(
            "engine_configured",
            memory_limit=self.memory_limit,
            threads=self.threads,
        )

    def create_table_from_parquet(
        self,
        table_name: str,
        parquet_path: Path,
        view: bool = True,
    ) -> None:
        """
        Create table/view from Parquet file(s).

        Args:
            table_name: Name for the table
            parquet_path: Path to Parquet file or directory
            view: Create view instead of loading data
        """
        if parquet_path.is_dir():
            pattern = f"{parquet_path}/**/*.parquet"
        else:
            pattern = str(parquet_path)

        if view:
            # Create view (no data copy)
            sql = f"CREATE OR REPLACE VIEW {table_name} AS SELECT * FROM read_parquet('{pattern}')"
        else:
            # Create table (loads data)
            sql = f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM read_parquet('{pattern}')"

        self.conn.execute(sql)

        self.logger.info(
            "table_created",
            table_name=table_name,
            source=pattern,
            type="view" if view else "table",
        )

    def execute_query(self, sql: str) -> duckdb.DuckDBPyRelation:
        """
        Execute SQL query.

        Args:
            sql: SQL query string

        Returns:
            Query result relation
        """
        try:
            result = self.conn.execute(sql)
            self.logger.debug("query_executed", sql=sql[:100])
            return result

        except Exception as e:
            self.logger.error("query_failed", sql=sql[:100], error=str(e))
            raise

    def query_to_df(self, sql: str, use_polars: bool = False) -> Any:
        """
        Execute query and return as DataFrame.

        Args:
            sql: SQL query
            use_polars: Return Polars DataFrame instead of Pandas

        Returns:
            DataFrame
        """
        result = self.execute_query(sql)

        if use_polars:
            return result.pl()
        else:
            return result.df()

    def query_to_parquet(self, sql: str, output_path: Path) -> None:
        """
        Execute query and write results to Parquet.

        Args:
            sql: SQL query
            output_path: Output Parquet file path
        """
        write_sql = f"COPY ({sql}) TO '{output_path}' (FORMAT PARQUET, COMPRESSION SNAPPY)"
        self.execute_query(write_sql)

        self.logger.info("query_exported", output=str(output_path))

    def create_materialized_view(
        self,
        view_name: str,
        sql: str,
        refresh: bool = False,
    ) -> None:
        """
        Create a materialized view (table from query).

        Args:
            view_name: Name for the materialized view
            sql: SQL query defining the view
            refresh: Refresh if already exists
        """
        if refresh:
            # Drop and recreate
            self.conn.execute(f"DROP TABLE IF EXISTS {view_name}")

        create_sql = f"CREATE TABLE {view_name} AS {sql}"
        self.execute_query(create_sql)

        self.logger.info("materialized_view_created", view_name=view_name)

    def refresh_materialized_view(self, view_name: str, sql: str) -> None:
        """
        Refresh a materialized view.

        Args:
            view_name: Name of the view to refresh
            sql: SQL query defining the view
        """
        self.create_materialized_view(view_name, sql, refresh=True)

    def get_table_info(self, table_name: str) -> List[Tuple[str, str]]:
        """
        Get schema information for a table.

        Args:
            table_name: Name of the table

        Returns:
            List of (column_name, column_type) tuples
        """
        result = self.conn.execute(f"DESCRIBE {table_name}").fetchall()
        return [(row[0], row[1]) for row in result]

    def get_table_stats(self, table_name: str) -> Dict[str, Any]:
        """
        Get statistics for a table.

        Args:
            table_name: Name of the table

        Returns:
            Dictionary with table statistics
        """
        row_count = self.conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]

        # Get memory usage
        size_query = f"SELECT SUM(pg_column_size(t.*)) FROM {table_name} t"
        try:
            size_bytes = self.conn.execute(size_query).fetchone()[0] or 0
        except:
            size_bytes = 0

        # Get column count
        columns = self.get_table_info(table_name)

        return {
            "row_count": row_count,
            "column_count": len(columns),
            "size_bytes": size_bytes,
            "size_mb": size_bytes / (1024 * 1024) if size_bytes > 0 else 0,
        }

    def list_tables(self) -> List[str]:
        """
        List all tables in the database.

        Returns:
            List of table names
        """
        result = self.conn.execute("SHOW TABLES").fetchall()
        return [row[0] for row in result]

    def analyze_query(self, sql: str) -> str:
        """
        Get query execution plan.

        Args:
            sql: SQL query

        Returns:
            Query plan as string
        """
        result = self.conn.execute(f"EXPLAIN {sql}").fetchall()
        return "\n".join([row[1] for row in result])

    def close(self) -> None:
        """Close database connection."""
        self.conn.close()
        self.logger.info("connection_closed")

    def __enter__(self) -> "DuckDBEngine":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        self.close()


class QueryCache:
    """Simple query result cache."""

    def __init__(self, max_size_mb: int = 512, ttl_seconds: int = 3600):
        """
        Initialize query cache.

        Args:
            max_size_mb: Maximum cache size in MB
            ttl_seconds: Time-to-live for cached results
        """
        self.max_size_mb = max_size_mb
        self.ttl_seconds = ttl_seconds
        self.cache: Dict[str, Any] = {}
        self.timestamps: Dict[str, float] = {}
        self.logger = logger

    def get(self, query_hash: str) -> Optional[Any]:
        """
        Get cached query result.

        Args:
            query_hash: Hash of the query

        Returns:
            Cached result or None
        """
        import time

        if query_hash not in self.cache:
            return None

        # Check if expired
        if time.time() - self.timestamps[query_hash] > self.ttl_seconds:
            self._evict(query_hash)
            return None

        self.logger.debug("cache_hit", query_hash=query_hash)
        return self.cache[query_hash]

    def put(self, query_hash: str, result: Any) -> None:
        """
        Cache query result.

        Args:
            query_hash: Hash of the query
            result: Query result to cache
        """
        import time

        self.cache[query_hash] = result
        self.timestamps[query_hash] = time.time()

        self.logger.debug("cache_put", query_hash=query_hash)

    def _evict(self, query_hash: str) -> None:
        """Evict entry from cache."""
        if query_hash in self.cache:
            del self.cache[query_hash]
            del self.timestamps[query_hash]

    def clear(self) -> None:
        """Clear all cached entries."""
        self.cache.clear()
        self.timestamps.clear()
        self.logger.info("cache_cleared")


class MaterializedViewManager:
    """Manage materialized views and refresh schedules."""

    def __init__(self, engine: DuckDBEngine):
        """
        Initialize view manager.

        Args:
            engine: DuckDB engine instance
        """
        self.engine = engine
        self.views: Dict[str, str] = {}  # view_name -> sql
        self.logger = logger

    def register_view(self, view_name: str, sql: str) -> None:
        """
        Register a materialized view definition.

        Args:
            view_name: Name of the view
            sql: SQL query defining the view
        """
        self.views[view_name] = sql
        self.logger.info("view_registered", view_name=view_name)

    def create_all(self) -> None:
        """Create all registered materialized views."""
        for view_name, sql in self.views.items():
            self.engine.create_materialized_view(view_name, sql)

    def refresh_all(self) -> None:
        """Refresh all materialized views."""
        for view_name, sql in self.views.items():
            self.engine.refresh_materialized_view(view_name, sql)
            self.logger.info("view_refreshed", view_name=view_name)

    def refresh_view(self, view_name: str) -> None:
        """
        Refresh specific materialized view.

        Args:
            view_name: Name of view to refresh
        """
        if view_name not in self.views:
            raise ValueError(f"View {view_name} not registered")

        sql = self.views[view_name]
        self.engine.refresh_materialized_view(view_name, sql)
