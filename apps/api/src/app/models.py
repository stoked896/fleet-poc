"""Import side-effect module: registers every ORM model on ``Base.metadata``.

Any process that touches the DB without going through the full router (e.g. the
arq worker, Alembic) imports this so cross-module foreign keys resolve.
"""

from app.modules.anomalies import models as _anomalies  # noqa: F401
from app.modules.maintenance import models as _maintenance  # noqa: F401
from app.modules.missions import models as _missions  # noqa: F401
from app.modules.telemetry import models as _telemetry  # noqa: F401
from app.modules.vehicles import models as _vehicles  # noqa: F401
from app.modules.zones import models as _zones  # noqa: F401
