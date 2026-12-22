"""Non-mutating checks for known Transformers dependency conflicts."""
from importlib.metadata import distribution, PackageNotFoundError, version
from packaging.requirements import Requirement


def transformer_conflicts():
    """Report installed package requirements, without importing or changing any model."""
    result = []
    try:
        installed = version("transformers")
    except PackageNotFoundError:
        installed = None
    for name in ("omnivoice", "vibevoice"):
        try:
            deps = distribution(name).requires or []
        except PackageNotFoundError:
            continue
        for item in deps:
            try:
                req = Requirement(item)
                if req.name.lower() != "transformers" or (req.marker and not req.marker.evaluate()):
                    continue
                if not installed or not req.specifier.contains(installed, prereleases=True):
                    result.append(f"{name}: transformers{req.specifier} (đang có {installed or 'chưa cài'})")
            except (ValueError, TypeError):
                continue
    return result
