"""Register adapters without changing the browser or write engine."""

from .base import Adapter, SemanticAdapter
from .jobbnorge import JobbnorgeAdapter

ADAPTERS = {"jobbnorge": JobbnorgeAdapter, "generic": SemanticAdapter}


def adapter_for(url, platform="auto", allowed_hosts=()):
    if platform == "auto":
        platform = "jobbnorge" if JobbnorgeAdapter().accepts(url) else "generic"
    adapter = ADAPTERS[platform](allowed_hosts=allowed_hosts)
    if not adapter.accepts(url):
        raise ValueError(
            "URL not approved. For other sites, provide --platform generic --allow-host EXACT_HOST"
        )
    return adapter


__all__ = ["ADAPTERS", "Adapter", "adapter_for"]
