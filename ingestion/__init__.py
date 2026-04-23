"""TerraFlux ingestion package.

Implements the DataSource protocol from the system-design spec (§3.1) for
each supported upstream API, plus a thin SQLite storage layer that mirrors
the schema in §4.
"""
