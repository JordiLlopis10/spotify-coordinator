"""Perfiles de hypothesis: HYPOTHESIS_PROFILE=thorough para buscar casos raros más a fondo."""
import os

from hypothesis import HealthCheck, settings

# Sin deadline: en Windows con OneDrive una escritura puntual puede tardar cientos de ms y
# hypothesis lo tomaría por un fallo intermitente.
settings.register_profile("default", deadline=None)
settings.register_profile("thorough", deadline=None, max_examples=1000,
                          suppress_health_check=[HealthCheck.too_slow])
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
