-- Run once in the Supabase SQL editor.
create extension if not exists vector;

create table if not exists documents (
    id           uuid primary key default gen_random_uuid(),
    session_id   uuid not null,
    filename     text not null,
    storage_path text not null,
    file_hash    text not null,
    size_bytes   integer not null,
    page_count   integer,
    chunk_count  integer,
    status       text not null default 'processing'
                 check (status in ('processing', 'ready', 'failed')),
    error        text,
    created_at   timestamptz not null default now(),
    unique (session_id, file_hash)
);

create table if not exists chunks (
    id          bigint generated always as identity primary key,
    document_id uuid not null references documents(id) on delete cascade,
    page_number integer not null,
    chunk_index integer not null,
    content     text not null,
    embedding   vector(768) not null,
    unique (document_id, chunk_index)
);

create table if not exists chat_messages (
    id         bigint generated always as identity primary key,
    session_id uuid not null,
    question   text not null,
    answer     text not null,
    found      boolean not null,
    sources    jsonb not null default '[]',
    created_at timestamptz not null default now()
);

-- Approximate nearest-neighbour index for cosine distance.
create index if not exists chunks_embedding_idx
    on chunks using hnsw (embedding vector_cosine_ops);
create index if not exists chat_session_idx
    on chat_messages (session_id, created_at);

-- RLS on with no policies: Supabase's public (anon) API cannot read these tables.
-- The backend connects with the database password and is not restricted by this.
alter table documents     enable row level security;
alter table chunks        enable row level security;
alter table chat_messages enable row level security;
