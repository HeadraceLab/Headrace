"""
Source walk of R projects - the R manifests, and the output of the R toolchain that a walk skips

Depends on nothing of the package, so source_walk (which re-exports the tables) can use it.
"""

import os
from typing import Optional

# The manifests of an R project: DESCRIPTION (a package, or a project declaring its packages), renv.lock, NAMESPACE
# and .Rbuildignore (beside a package's DESCRIPTION), an RStudio project file (*.Rproj) and the targets script
# (_targets.R); the first, second, fifth and sixth mark a project for detection (R_MARKER_FILES, with an .R or .r file
# within three levels; none is read there), the family index reads and watches all six. Skipped beside them: renv's
# library renv/ (renv.lock), the targets store _targets/ (_targets.R), revdepcheck's revdep/ (a package's DESCRIPTION)
R_DESCRIPTION, RENV_LOCK, R_NAMESPACE, R_BUILD_IGNORE = "DESCRIPTION", "renv.lock", "NAMESPACE", ".Rbuildignore"
RPROJ_FILE, TARGETS_SCRIPT = "*.Rproj", "_targets.R"
R_MARKER_FILES = (R_DESCRIPTION, RENV_LOCK, TARGETS_SCRIPT, RPROJ_FILE)
# The strong markers place R before package.json in the detection order; renv.lock and *.Rproj alone (RStudio writes
# one for any folder it opens) place it after the other families' code manifests (decisions Addendum 12)
R_STRONG_MARKER_FILES = (R_DESCRIPTION, TARGETS_SCRIPT)
R_MANIFESTS = (R_DESCRIPTION, RENV_LOCK, R_NAMESPACE, R_BUILD_IGNORE, RPROJ_FILE, TARGETS_SCRIPT)
R_OUTPUT_DIRS = {"renv": (RENV_LOCK,), "_targets": (TARGETS_SCRIPT,), "revdep": (R_DESCRIPTION,)}
# The output of the R documentation toolchain (design section 2), skipped at any depth: pkgdown's site docs/ beside
# a _pkgdown.yml (or a pkgdown/_pkgdown.yml), and the <stem>_cache (knitr) and <stem>_files (rmarkdown, Quarto)
# directories beside a document of the same stem
PKGDOWN_SITE, PKGDOWN_CONFIGS = "docs", ("_pkgdown.yml", "_pkgdown.yaml", "pkgdown/_pkgdown.yml",
                                         "pkgdown/_pkgdown.yaml")
DOCUMENT_OUTPUT_SUFFIXES = ("_cache", "_files")
DOCUMENT_SUFFIXES = (".Rmd", ".rmd", ".qmd", ".Rmarkdown")


def skips_r_output(parent: str, name: str) -> bool:
    """Whether the directory named name under parent is output of the R documentation toolchain (r_output_source
    names the file that makes it so)"""
    return r_output_source(parent, name) is not None


def r_output_source(parent: str, name: str) -> Optional[str]:
    """The file that makes the directory named name under parent output of the R documentation toolchain, as a POSIX
    path relative to parent, None when none does: for docs the first pkgdown configuration of PKGDOWN_CONFIGS there,
    for <stem>_cache or <stem>_files the first document <stem>.Rmd, .rmd, .qmd or .Rmarkdown beside it"""
    if name == PKGDOWN_SITE:
        return next((config for config in PKGDOWN_CONFIGS if os.path.isfile(os.path.join(parent, *config.split("/")))),
                    None)
    for suffix in DOCUMENT_OUTPUT_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            stem = name[:-len(suffix)]
            return next((stem + document for document in DOCUMENT_SUFFIXES
                         if os.path.isfile(os.path.join(parent, stem + document))), None)
    return None
