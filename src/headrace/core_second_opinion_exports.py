"""
Core second opinion exports - the second opinion's closed paths asked by the API's exporters that hold no Headrace
instance (RuleUI.export_config, TeamCollaboration.export_rules): the lead's invariant 3, every writer asks first, and
the third look's N3. The exporters ask the loader (design K1, row C06-4: ConfigManager is the one judge of whether the
rules file can be loaded), so that what closes for them is what closes for a guard's checker (closing_of): the second
opinion the rules name, or every path while the rules file cannot be loaded, one the loader refused
(config_not_read.REFUSAL_KINDS) as well as one that cannot be read or parsed. Above both the opinion
(core_second_opinion) and what it closes (core_second_opinion_closed), so that neither imports the other here.
"""
import os
from typing import Optional

from .config import ConfigManager
from .config_lint_problems import thread_capture
from .config_loaded_files import LOADED
from .core_rules_file import unloaded_of
from .core_second_opinion import of_rules
from .core_second_opinion_closed import NotLoaded, closed_reason
from .unsearchable import untold_state


def closing_in_project(project_path):
    """What closes paths for a writer of the API that holds no guard, as the loader answers for the project's rules
    (ConfigManager), read silently (its warnings are the guard's and rules check's to say): NotLoaded while the rules
    file is there and cannot be loaded (core_rules_file.unloaded_of, the record a guard's checker holds as
    rules_unloadable), else the second opinion the rules name, None when they name none. A project whose contents
    cannot be told (the guard refuses it, unsearchable.project_or_refused), such as the project "." while the current
    directory is gone, cannot tell what its rules close either: NotLoaded with that state as the reason"""
    told = untold_state(project_path)
    if told is not None:
        return NotLoaded(LOADED["rules"].path, told.reason)
    with thread_capture():
        manager = ConfigManager(project_path)
        unloaded = unloaded_of(manager)
        if unloaded is not None:
            return NotLoaded(unloaded.path, unloaded.reason)
        return of_rules(manager.config, project_path)


def closed_in_project(project_path, path) -> Optional[str]:
    """closed_reason for a writer of the API that holds no guard: what closes for the project (closing_in_project),
    asked with the path as given (made absolute); while the rules file cannot be loaded, every file of the project is
    closed (core_second_opinion_closed.NotLoaded)"""
    opinion = closing_in_project(project_path)
    shown = os.path.abspath(os.fspath(path))
    return closed_reason(opinion, project_path, shown, shown) if opinion is not None else None


def export_refusal(project_path, path, what: str) -> Optional[str]:
    """Why the second opinion closes the path an exporter of the API would write (closed_in_project), None when it
    does not: logged as "<what> refused: <the reason>", and kept by the exporter for its caller beside its answer
    False (RuleUI.export_refusal, TeamCollaboration.export_refusal; the designer's words of 2026-12-22: "A closure with
    no reason is the other silence")"""
    closed = closed_in_project(project_path, path)
    if not closed:
        return None
    from .utils import write_log  # looked up at the call, as before: a caller that replaces it hears the refusal
    write_log(f"{what} refused: {closed}", "warning")
    return closed
