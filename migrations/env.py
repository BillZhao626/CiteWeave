from alembic import context

from citeweave import agent_models, answer_candidate_models, conversation_models  # noqa: F401
from citeweave.db import engine
from citeweave.domain import Base
from citeweave.evaluation import dev_campaign_models  # noqa: F401 -- evaluation-only metadata
from citeweave.evaluation.foundation.database_safety import ownership_active, require_owned_database

with engine().connect() as connection:
    if ownership_active():
        require_owned_database(connection)
        # The read guard begins an implicit transaction; let Alembic own its DDL transaction.
        connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_object=lambda obj, name, type_, reflected, compare_to: (
            not (
                type_ == "table"
                and reflected
                and not name.startswith(("cw1_", "cw2_", "cw5_", "cw6_", "cw7_"))
            )
        ),
    )
    with context.begin_transaction():
        context.run_migrations()
