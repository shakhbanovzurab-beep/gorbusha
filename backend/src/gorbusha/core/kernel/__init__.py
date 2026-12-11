"""Framework-free domain kernel: the database, tenancy scope, errors, identifiers.

It depends on no FastAPI, SQLAlchemy, Redis, TaskIQ, HTTP client or telemetry library;
import-linter enforces this (the "Pure kernel" contract in pyproject.toml).
"""
