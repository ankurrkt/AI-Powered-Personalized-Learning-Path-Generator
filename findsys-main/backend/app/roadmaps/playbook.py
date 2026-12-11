"""Curated, local practice guidance; no generated or unverified resource claims."""

PLAYBOOK = {
    "python": ("Python", ["Core syntax and data types", "Functions and modules", "Collections and error handling", "Testing and maintainable code"]),
    "java": ("Java", ["Types and control flow", "Classes and interfaces", "Collections and exceptions", "Testing and application structure"]),
    "cpp": ("C++", ["Types and control flow", "Functions and classes", "STL containers", "Memory and testing fundamentals"]),
    "javascript": ("JavaScript", ["Language fundamentals", "Functions and objects", "Async programming", "Browser and runtime APIs"]),
    "html": ("HTML", ["Semantic structure", "Forms and accessible controls", "Metadata and document outline"]),
    "css": ("CSS", ["Selectors and cascade", "Layout with flexbox and grid", "Responsive design", "Accessible visual states"]),
    "react": ("React", ["Components and props", "State and events", "Effects and data flow", "Accessible component composition"]),
    "nodejs": ("Node.js", ["Runtime and modules", "HTTP and asynchronous I/O", "API and error handling", "Configuration and testing"]),
    "sql": ("SQL", ["Filtering and sorting", "Joins and aggregation", "Subqueries and transactions", "Query validation"]),
    "dbms": ("Database Management Systems", ["Relational modeling", "Constraints and normalization", "Transactions and indexes", "Backup and consistency concepts"]),
    "machine_learning": ("Machine Learning", ["Problem framing and baselines", "Data splits and leakage", "Model training and validation", "Metrics and error analysis"]),
    "deep_learning": ("Deep Learning", ["Tensor and neural network concepts", "Training loops and optimization", "Overfitting and regularization", "Evaluation and reproducibility"]),
    "data_science": ("Data Science", ["Question framing", "Data cleaning and exploration", "Statistical interpretation", "Communicating findings"]),
    "nlp": ("Natural Language Processing", ["Text preprocessing", "Representations and features", "Task-specific modeling", "Evaluation and error review"]),
    "data_structures_algorithms": ("Data Structures & Algorithms", ["Complexity and arrays", "Hash maps and sets", "Trees and graphs", "Problem decomposition and testing"]),
    "operating_systems": ("Operating Systems", ["Processes and threads", "Memory and virtual memory", "Files and permissions", "Concurrency and observability"]),
    "computer_networks": ("Computer Networks", ["Addressing and layers", "DNS and transport", "HTTP and TLS concepts", "Diagnosing request paths"]),
    "oop": ("Object-Oriented Programming", ["Encapsulation and responsibility", "Composition and interfaces", "Polymorphism and substitution", "Refactoring and tests"]),
    "communication": ("Communication", ["Audience and purpose", "Concise written updates", "Explaining evidence and uncertainty", "Listening and feedback"]),
    "critical_thinking": ("Critical Thinking", ["Separate claims from evidence", "Check assumptions", "Compare alternative explanations", "State uncertainty and limits"]),
    "attention_to_detail": ("Attention to Detail", ["Create a verification checklist", "Check edge cases", "Review evidence and documentation", "Use a repeatable quality pass"]),
    "problem_solving": ("Problem Solving", ["Clarify the problem", "Break work into testable parts", "Compare solution options", "Validate and reflect on outcomes"]),
}


def activities(skill_key: str, item_type: str):
    name, _ = PLAYBOOK.get(skill_key, (skill_key.replace("_", " ").title(), ["Build foundational understanding", "Apply the concept", "Review and validate the result"]))
    if item_type in {"assessment", "evidence_review"}:
        return [
            {"title": f"Establish current {name} evidence", "exercise_type": "assessment" if item_type == "assessment" else "reflection",
             "instructions": "Complete the available in-app assessment and review its feedback." if item_type == "assessment" else "Record a concrete example of this skill, the work produced, and evidence that can be reviewed.",
             "expected_output": "A current, complete assessment result." if item_type == "assessment" else "A concise evidence note with a link or artifact reference.", "estimated_hours": 0.5 if item_type == "assessment" else 1.0},
        ]
    return [
        {"title": f"{name} guided practice", "exercise_type": "practice", "instructions": f"Work through a small, self-contained practice task applying {name}. Keep notes on decisions and questions.", "expected_output": "A working example and short explanation of the approach.", "estimated_hours": 1.0},
        {"title": f"{name} portfolio exercise", "exercise_type": "project", "instructions": f"Create a small artifact that demonstrates {name}; include a README or reflection describing choices, checks, and limitations.", "expected_output": "A reviewable artifact with clear evidence of the skill.", "estimated_hours": 2.0},
    ]
