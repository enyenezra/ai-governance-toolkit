import argparse
import os
from pathlib import Path

from aigovkit.connectors import InventoryConnector, JsonInventoryConnector
from aigovkit.seed_systems import SEED_MEMBER, seed_ai_systems
from aigovkit.storage import PostgresInventory
from aigovkit.tenancy import Session, configured_tenants, schema_for

IMPORT_MEMBER = "json-import"


def targets(
    tenant: str | None, scopes: dict[str, str]
) -> list[tuple[str | None, str | None]]:
    """Return the (tenant, schema) pairs this run touches.

    A selected tenant narrows the run to one schema; without a selection every
    configured tenant is prepared, and a deployment without tenants falls back
    to the default schema.
    """
    if tenant:
        return [(tenant, scopes[tenant])]
    return list(scopes.items()) or [(None, None)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize governance storage.")
    parser.add_argument(
        "--import-json", type=Path, help="Import or replace inventory by kind and ID."
    )
    parser.add_argument(
        "--tenant", help="Select a configured tenant for inventory import."
    )
    parser.add_argument(
        "--seed-ai-systems",
        action="store_true",
        help="Insert the three sample AI systems when they are absent.",
    )
    args = parser.parse_args()
    connector: InventoryConnector | None = (
        JsonInventoryConnector(args.import_json) if args.import_json else None
    )
    records = list(connector.records()) if connector else None
    try:
        tenants = configured_tenants()
    except ValueError:
        parser.error("Invalid tenant authentication configuration.")
    scopes = {tenant.id: schema_for(tenant.id) for tenant in tenants or []}
    if args.tenant and args.tenant not in scopes:
        parser.error("Select a configured tenant.")
    if records is not None and scopes and args.tenant is None:
        parser.error("Specify --tenant before importing inventory in tenant mode.")
    # Seeding writes an audit event per row, so an unqualified run would spread
    # unattributed sample data across every tenant schema.
    if args.seed_ai_systems and scopes and args.tenant is None:
        parser.error(
            "Specify --tenant before seeding sample AI systems in tenant mode."
        )
    dsn = os.environ.get("AIGOVKIT_DATABASE_URL")
    if not dsn:
        parser.error("Set AIGOVKIT_DATABASE_URL before bootstrapping.")
    for tenant_id, schema in targets(args.tenant, scopes):
        import_actor = (
            Session(tenant_id, "editor", member=IMPORT_MEMBER, credential="bootstrap")
            if records is not None
            else None
        )
        store = PostgresInventory(dsn, schema, actor=import_actor)
        store.initialize()
        if records is not None:
            store.put(records)
        if args.seed_ai_systems:
            # A dedicated store carries the seed identity so sample rows are
            # never attributed to the import actor. Notification rows still
            # follow EVENT_PRIORITIES.
            seed_store = PostgresInventory(
                dsn,
                schema,
                actor=Session(
                    tenant_id, "editor", member=SEED_MEMBER, credential="bootstrap"
                ),
            )
            count = seed_ai_systems(seed_store)
            print(f"Seeded {count} sample AI systems in schema {schema or 'default'}.")


if __name__ == "__main__":
    main()
