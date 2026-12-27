"""Pod catalogue: all 20 Domain Pods (20 Lead Agents + 80 Helpers = 100 logical agents)."""
from ..registry import Registry
from . import (
    pod01_email,
    pod02_tasks,
    pod03_github,
    pod04_cp,
    pod05_opportunities,
    pod06_supervisor,
    pod07_voice,
    pod08_academic,
    pod09_knowledge,
    pod10_finance,
    pod11_health,
    pod12_networking,
    pod13_career,
    pod14_devops,
    pod15_news,
    pod16_hackathon,
    pod17_security,
    pod18_reading,
    pod19_monitor,
    pod20_strategy,
)


def build_registry() -> Registry:
    reg = Registry()
    for module in (
        pod01_email,
        pod02_tasks,
        pod03_github,
        pod04_cp,
        pod05_opportunities,
        pod06_supervisor,
        pod07_voice,
        pod08_academic,
        pod09_knowledge,
        pod10_finance,
        pod11_health,
        pod12_networking,
        pod13_career,
        pod14_devops,
        pod15_news,
        pod16_hackathon,
        pod17_security,
        pod18_reading,
        pod19_monitor,
        pod20_strategy,
    ):
        reg.add_pod(module.LEAD, module.HELPERS)
    return reg
