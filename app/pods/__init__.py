"""Pod catalogue. PROVISIONAL: the original 20-Pod specification was not supplied, so the helper
line-ups for pods 2, 6 and 8 are proposals. Replace them here when the original is available."""
from ..registry import Registry
from . import (
    pod01_email,
    pod02_tasks,
    pod03_github,
    pod04_cp,
    pod06_supervisor,
    pod07_voice,
    pod08_academic,
    pod09_knowledge,
    pod18_reading,
    pod20_strategy,
)


def build_registry() -> Registry:
    reg = Registry()
    for module in (
        pod01_email,
        pod02_tasks,
        pod03_github,
        pod04_cp,
        pod06_supervisor,
        pod07_voice,
        pod08_academic,
        pod09_knowledge,
        pod18_reading,
        pod20_strategy,
    ):
        reg.add_pod(module.LEAD, module.HELPERS)
    return reg
