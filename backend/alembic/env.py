"""Alembic environment.

The database URL comes from the application settings (``FU_DATABASE_URL``), so
the migration and the app can never disagree about which database they mean.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.db import Base

# Import every model module so Base.metadata is complete before autogenerate.
from app.modules.activities import models as activities_models  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.exercises import models as exercises_models  # noqa: F401
from app.modules.gear import models as gear_models  # noqa: F401
from app.modules.goals import models as goals_models  # noqa: F401
from app.modules.opengym_compat import account as opengym_account_models  # noqa: F401
from app.modules.opengym_compat import calendar as opengym_calendar_models  # noqa: F401
from app.modules.opengym_compat import oidc as opengym_oidc_models  # noqa: F401
from app.modules.opengym_compat import passkeys as opengym_passkey_models  # noqa: F401
from app.modules.opengym_compat import push as opengym_push_models  # noqa: F401
from app.modules.opengym_compat import routes as opengym_models  # noqa: F401
from app.modules.sharing import models as sharing_models  # noqa: F401
from app.modules.training import models as training_models  # noqa: F401
from app.modules.users import models as users_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the SQL without connecting."""

    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply the migrations to the configured database."""

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
