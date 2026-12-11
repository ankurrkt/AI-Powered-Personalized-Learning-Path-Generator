"""Explicit allowlist of public, openly licensed learning documentation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceSpec:
    url: str
    title: str
    skills: tuple[str, ...]
    license_name: str
    license_url: str


SOURCES = (
    SourceSpec(
        "https://docs.python.org/3/tutorial/datastructures.html",
        "Python Tutorial: Data Structures",
        ("python", "data_structures_algorithms"),
        "Python Software Foundation License",
        "https://docs.python.org/3/license.html",
    ),
    SourceSpec(
        "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide",
        "JavaScript Guide",
        ("javascript",),
        "Creative Commons Attribution-ShareAlike",
        "https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license",
    ),
    SourceSpec(
        "https://developer.mozilla.org/en-US/docs/Web/HTML",
        "HTML: HyperText Markup Language",
        ("html",),
        "Creative Commons Attribution-ShareAlike",
        "https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license",
    ),
    SourceSpec(
        "https://developer.mozilla.org/en-US/docs/Web/CSS",
        "CSS: Cascading Style Sheets",
        ("css",),
        "Creative Commons Attribution-ShareAlike",
        "https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license",
    ),
    SourceSpec(
        "https://react.dev/learn",
        "Learn React",
        ("react", "javascript"),
        "MIT License",
        "https://github.com/reactjs/react.dev/blob/main/LICENSE",
    ),
    SourceSpec(
        "https://react.dev/learn/passing-props-to-a-component",
        "Passing Props to a Component",
        ("react", "javascript"),
        "MIT License",
        "https://github.com/reactjs/react.dev/blob/main/LICENSE",
    ),
    SourceSpec(
        "https://react.dev/learn/state-a-components-memory",
        "State: A Component's Memory",
        ("react", "javascript"),
        "MIT License",
        "https://github.com/reactjs/react.dev/blob/main/LICENSE",
    ),
    SourceSpec(
        "https://react.dev/learn/rendering-lists",
        "Rendering Lists",
        ("react", "javascript"),
        "MIT License",
        "https://github.com/reactjs/react.dev/blob/main/LICENSE",
    ),
    SourceSpec(
        "https://scikit-learn.org/stable/getting_started.html",
        "Getting Started with scikit-learn",
        ("machine_learning", "python"),
        "BSD 3-Clause License",
        "https://github.com/scikit-learn/scikit-learn/blob/main/COPYING",
    ),
    SourceSpec(
        "https://nodejs.org/en/learn/getting-started/introduction-to-nodejs",
        "Introduction to Node.js",
        ("nodejs", "javascript"),
        "MIT License",
        "https://github.com/nodejs/nodejs.org/blob/main/LICENSE",
    ),
    SourceSpec(
        "https://www.postgresql.org/docs/current/tutorial.html",
        "PostgreSQL Tutorial",
        ("sql", "dbms"),
        "PostgreSQL License",
        "https://www.postgresql.org/about/licence/",
    ),
    SourceSpec(
        "https://www.postgresql.org/docs/current/tutorial-select.html",
        "PostgreSQL Tutorial: Querying a Table",
        ("sql", "dbms"),
        "PostgreSQL License",
        "https://www.postgresql.org/about/licence/",
    ),
    SourceSpec(
        "https://www.postgresql.org/docs/current/tutorial-join.html",
        "PostgreSQL Tutorial: Joins Between Tables",
        ("sql", "dbms"),
        "PostgreSQL License",
        "https://www.postgresql.org/about/licence/",
    ),
)
