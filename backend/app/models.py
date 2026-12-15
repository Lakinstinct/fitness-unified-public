"""Import every model module so the whole schema is registered at once.

SQLAlchemy resolves a foreign key by looking the target table up in the
metadata, so a script that imports one model in isolation cannot build a mapper.
Importing this module first is the fix, and it is what ``main`` and the Alembic
environment do.
"""

from app.modules.activities import models as activities  # noqa: F401
from app.modules.auth import models as auth  # noqa: F401
from app.modules.exercises import models as exercises
from app.modules.gear import models as gear
from app.modules.goals import models as goals  # noqa: F401
from app.modules.opengym_compat import account as opengym_account  # noqa: F401  (invites, audit)
from app.modules.opengym_compat import calendar as opengym_calendar  # noqa: F401  (the feed)
from app.modules.opengym_compat import oidc as opengym_oidc  # noqa: F401  (links, states)
from app.modules.opengym_compat import passkeys as opengym_passkeys
from app.modules.opengym_compat import push as opengym_push  # noqa: F401  (push subscriptions)  # noqa: F401  (credentials, challenges)
from app.modules.opengym_compat import routes as opengym_compat  # noqa: F401  (its state table)
from app.modules.sharing import models as sharing  # noqa: F401  (codes, grants, consents, log)
from app.modules.training import models as training  # noqa: F401
from app.modules.users import models as users  # noqa: F401

__all__ = ["activities", "auth", "exercises", "gear", "goals", "opengym_compat", "opengym_account", "opengym_passkeys", "opengym_calendar", "opengym_push", "opengym_oidc", "sharing", "training", "users"]
