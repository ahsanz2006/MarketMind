# ADR 0001: Local modular monolith and separate analytical snapshots

Accepted 2026-12-06. Use one typed Python package and independently invoked workers. PostgreSQL owns
transactional records; Parquet snapshots own bulk analytics. DuckDB/Polars avoid materializing raw CSVs.
This fits a 16 GB M2 and allows service separation later without imposing distributed transactions now.
No frontend is generated. Alembic replaces one-time SQL bootstrap. Local bearer auth is an explicit
single-owner boundary, not a multi-user production authentication scheme.
