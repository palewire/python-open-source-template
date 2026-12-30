"""Configuration file for the Sphinx documentation builder."""

from datetime import UTC, datetime
from importlib.metadata import metadata
from importlib.metadata import version as distribution_version

distribution = metadata("your-package-name")
project = distribution["Name"]
author = distribution["Author"] or distribution["Author-email"]
version = distribution_version(project)
release = version
year = datetime.now(UTC).year
copyright = f"{year}, {author}"

language = "en"
templates_path = ["_templates"]
html_static_path = []
# Remove "api.md" once your package exists. See TEMPLATE_SETUP.md.
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", "api.md"]
pygments_style = "sphinx"

extensions = [
    "palewire",
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
    "sphinx_copybutton",
]

autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_default_options = {
    "members": True,
    "member-order": "bysource",
    "special-members": "__init__",
    "undoc-members": True,
    "show-inheritance": True,
}
autosummary_generate = True

nitpicky = True
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}
# Some libraries publish no list of names that Sphinx can link to, so a type hint
# from one of them fails the strict build. First try adding the library to
# intersphinx_mapping. If it has no list, silence its names here.
nitpick_ignore_regex = [
    # ("py:.*", r"(pydantic|starlette)\..*"),
]

linkcheck_timeout = 10
linkcheck_retries = 2
# The starter links point nowhere until you fill them in. Delete this after.
linkcheck_ignore = [r".*your-(org|package-name).*"]

html_theme = "palewire"
# Set this after choosing the production documentation URL. The Palewire extension
# derives the theme canonical URL from html_baseurl.
# html_baseurl = "https://docs.example.com/"
palewire_layout = "wide"
palewire_navigation = "minimal"
