"""Registered file operations with typed, revalidated targets and bounded plans."""
from dataclasses import dataclass
from datetime import datetime

from services import commands, intents


@dataclass(frozen=True)
class Capability:
    identifier: str
    description: str
    target_types: tuple
    permission: str
    risk: str
    input_schema: str
    handler: str
    cancellation: str = "before each step"
    result_schema: str = "Result(state, message, completed)"


REGISTRY = {
    "open": Capability("open", "Open selected file or folder", ("file", "folder"), "approved folder", "low", "Match", "open"),
    "parent": Capability("parent", "Open containing folder", ("file", "folder"), "approved folder", "low", "Match", "parent"),
    "copy_path": Capability("copy_path", "Copy selected path", ("file", "folder"), "approved folder + confirmation", "sensitive", "Match", "copy_path"),
    "metadata": Capability("metadata", "Show selected file location, size and date", ("file", "folder"), "approved folder", "low", "Match", "metadata"),
}


# Resource actions share the registry but use the existing resource-specific
# resolvers; only REGISTRY above is eligible for multi-step file plans.
RESOURCE_REGISTRY = {
    "app": Capability("app", "Launch a fixed or registered app", ("app",), "registered executable or fixed system app; registered apps require confirmation", "sensitive", "Program or fixed app ID", "launch_app"),
    "site": Capability("site", "Open a saved website", ("site",), "saved HTTPS/HTTP site", "network", "saved URL", "site"),
    "note": Capability("note", "Open a saved note", ("note",), "existing note ID", "low", "note ID", "note"),
    "project": Capability("project", "Open saved project", ("project",), "existing project name", "low", "project ID", "project"),
    "workspace": Capability("workspace", "Review workspace restoration", ("workspace",), "explicit selection and existing workspace protection", "sensitive", "workspace ID", "workspace"),
    "setting": Capability("setting", "Open supported settings", ("setting",), "fixed settings identifier", "low", "setting ID", "open_setting"),
    "utility": Capability("utility", "Open Pacecrest utility", ("utility",), "fixed page identifier", "low", "page ID", "open_utility"),
    "switch": Capability("switch", "Switch to a supported open window", ("app",), "explicit selection, existing window", "low", "Window", "switch_window"),
}


def execute(match, steps, roots, handlers, active=lambda: True, confirm=lambda _: False):
    """Resolve dependencies before any action; revalidate identity before and after consent.
    Handlers are application-owned callables, never supplied by an intent or a model.
    """
    if not steps or len(steps) > intents.MAX_STEPS or not all(s in REGISTRY and s in handlers for s in steps) or len(set(steps)) != len(steps):
        return intents.Result("unsupported", "This workflow contains unsupported or repeated steps.")
    if any(s in ("open", "parent") for s in steps[:-1]):
        return intents.Result("unsupported", "Opening must be the last step.")
    completed, messages = [], []
    def fail(state, message):
        return intents.Result("partial" if completed else state, message, completed=tuple(completed))
    for step in steps:
        if not active():
            return fail("cancelled", "Command cancelled.")
        spec = REGISTRY[step]
        if ("folder" if match.folder else "file") not in spec.target_types:
            return fail("unsupported", "This operation does not support that target.")
        path = commands.verified(match, roots(), source=True)
        if not path:
            return fail("permission_required", "That file or folder changed, is missing or is no longer permitted.")
        if spec.risk == "sensitive" and not confirm(spec):
            return fail("cancelled", "Copy cancelled.")
        if not active():
            return fail("cancelled", "Command cancelled.")
        path = commands.verified(match, roots(), source=True)
        if not path:
            return fail("permission_required", "That file or folder changed, is missing or is no longer permitted.")
        if step == "open" and not match.folder and not commands.openable(path):
            return fail("unsupported", "Source files can be searched or read, but cannot be launched.")
        if step == "parent":
            path = commands.allowed(path.parent, roots(), "folder")
            if not path:
                return fail("permission_required", "The containing folder is outside your approved locations.")
        if not active():
            return fail("cancelled", "Command cancelled.")
        try:
            if not handlers[step](path):
                return fail("execution_failure", "Windows could not complete " + spec.description.lower() + ".")
        except (OSError, RuntimeError, ValueError):
            return fail("execution_failure", "The operation could not be completed.")
        completed.append(step)
        if step == "metadata":
            messages.append(f"{path.parent} · {match.size:,} bytes · Modified {datetime.fromtimestamp(match.modified):%Y-%m-%d %H:%M}")
        elif step == "copy_path":
            messages.append("Path copied")
        else:
            messages.append("Opening on this PC")
    return intents.Result("success", " • ".join(messages), completed=tuple(completed))
