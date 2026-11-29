"""All SQL lives here. Every query is parameterised and scoped to a session."""
from contextlib import contextmanager

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

DOCUMENT_COLUMNS = (
    "id, filename, storage_path, size_bytes, page_count, chunk_count, status, error, created_at"
)


class Database:
    def __init__(self, url: str):
        self.pool = ConnectionPool(
            url,
            min_size=1,
            max_size=5,
            # prepare_threshold=None keeps this compatible with Supabase's pooler.
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
            configure=self._configure,
            check=ConnectionPool.check_connection,
            open=True,
        )

    @staticmethod
    def _configure(conn: psycopg.Connection) -> None:
        register_vector(conn)
        conn.commit()

    @contextmanager
    def connection(self):
        with self.pool.connection() as conn:
            yield conn

    def close(self) -> None:
        self.pool.close()

    def ping(self) -> None:
        with self.connection() as conn:
            conn.execute("select 1")

    # documents -----------------------------------------------------------
    def find_by_hash(self, session_id, file_hash):
        with self.connection() as conn:
            return conn.execute(
                f"select {DOCUMENT_COLUMNS} from documents "
                "where session_id = %s and file_hash = %s",
                (session_id, file_hash),
            ).fetchone()

    def create_document(self, doc_id, session_id, filename, storage_path, file_hash, size):
        with self.connection() as conn:
            return conn.execute(
                "insert into documents "
                "(id, session_id, filename, storage_path, file_hash, size_bytes) "
                f"values (%s, %s, %s, %s, %s, %s) returning {DOCUMENT_COLUMNS}",
                (doc_id, session_id, filename, storage_path, file_hash, size),
            ).fetchone()

    def list_documents(self, session_id):
        with self.connection() as conn:
            return conn.execute(
                f"select {DOCUMENT_COLUMNS} from documents "
                "where session_id = %s order by created_at desc",
                (session_id,),
            ).fetchall()

    def get_document(self, session_id, doc_id):
        with self.connection() as conn:
            return conn.execute(
                f"select {DOCUMENT_COLUMNS} from documents where session_id = %s and id = %s",
                (session_id, doc_id),
            ).fetchone()

    def delete_document(self, session_id, doc_id) -> None:
        with self.connection() as conn:
            conn.execute(
                "delete from documents where session_id = %s and id = %s", (session_id, doc_id)
            )

    def save_chunks(self, doc_id, chunks, embeddings, page_count) -> None:
        """Insert all chunks and mark the document ready in one transaction."""
        with self.connection() as conn, conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    "insert into chunks "
                    "(document_id, page_number, chunk_index, content, embedding) "
                    "values (%s, %s, %s, %s, %s)",
                    [
                        (doc_id, c.page_number, c.chunk_index, c.content, np.array(e))
                        for c, e in zip(chunks, embeddings, strict=True)
                    ],
                )
            conn.execute(
                "update documents set status = 'ready', error = null, "
                "page_count = %s, chunk_count = %s where id = %s",
                (page_count, len(chunks), doc_id),
            )

    def mark_failed(self, doc_id, error: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "update documents set status = 'failed', error = %s where id = %s",
                (error, doc_id),
            )

    def fail_stale_documents(self) -> None:
        """Documents left 'processing' by a restart would otherwise never finish."""
        with self.connection() as conn:
            conn.execute(
                "update documents set status = 'failed', "
                "error = 'Processing was interrupted. Delete and upload again.' "
                "where status = 'processing' and created_at < now() - interval '15 minutes'"
            )

    # retrieval -----------------------------------------------------------
    def search(self, session_id, embedding, top_k, document_ids=None):
        query = np.array(embedding)
        filters = ["d.session_id = %(session)s", "d.status = 'ready'"]
        if document_ids:
            filters.append("d.id = any(%(ids)s)")
        sql = f"""
            select c.content, c.page_number, d.id as document_id, d.filename,
                   1 - (c.embedding <=> %(q)s) as similarity
            from chunks c join documents d on d.id = c.document_id
            where {" and ".join(filters)}
            order by c.embedding <=> %(q)s
            limit %(k)s
        """
        params = {"q": query, "session": session_id, "k": top_k, "ids": document_ids}
        with self.connection() as conn, conn.transaction():
            # With filters, a plain HNSW scan can return too few rows.
            # pgvector 0.8+ keeps scanning; older versions do not have the setting.
            try:
                with conn.transaction():
                    conn.execute("set local hnsw.iterative_scan = strict_order")
            except psycopg.Error:
                pass
            return conn.execute(sql, params).fetchall()

    # chat history --------------------------------------------------------
    def save_message(self, session_id, question, answer, found, sources) -> None:
        with self.connection() as conn:
            conn.execute(
                "insert into chat_messages (session_id, question, answer, found, sources) "
                "values (%s, %s, %s, %s, %s)",
                (session_id, question, answer, found, Jsonb(sources)),
            )

    def list_messages(self, session_id, limit: int = 50):
        with self.connection() as conn:
            rows = conn.execute(
                "select question, answer, found, sources, created_at from chat_messages "
                "where session_id = %s order by created_at desc, id desc limit %s",
                (session_id, limit),
            ).fetchall()
        return rows[::-1]
