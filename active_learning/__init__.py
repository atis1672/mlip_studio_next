"""MLIP Active Learning Studio: pool -> committee -> selection -> CASTEP -> labels -> fine-tune -> next round.

The package shares its model environments, language handling and help system with
MLIP Studio Next. Everything except ``al_worker.py`` runs in the application's own
Python; ``al_worker.py`` runs inside a model environment (mace, sevenn, orb, mattersim).
"""
from active_learning.constants import APP_NAME, SHORT_NAME, SCHEMA_VERSION  # noqa: F401
