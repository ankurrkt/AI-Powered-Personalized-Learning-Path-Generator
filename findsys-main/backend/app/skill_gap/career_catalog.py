"""Curated starting career requirements, maintained as editable data.

Targets and weights are configurable recommendations for this application. They
are not universal hiring standards and should be reviewed for each context.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class RequirementSpec:
    skill_key: str
    skill_name: str
    category: str
    target_score: float
    importance_weight: float
    recommended_priority: str
    rationale: str
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True)
class CareerSpec:
    career_id: str
    title: str
    description: str
    requirements: tuple[RequirementSpec, ...]


def r(key, name, category, target, weight, priority, rationale, dependencies=()):
    return RequirementSpec(key, name, category, target, weight, priority, rationale, tuple(dependencies))


CAREERS = (
    CareerSpec("data_scientist", "Data Scientist", "Uses statistics, programming, and machine learning to turn data into evidence and predictive insights.", (
        r("python", "Python", "technical", 75, 5, "high", "Python is commonly used to prepare data, build analyses, and prototype models."),
        r("data_science", "Data Science", "technical", 75, 5, "high", "Core methods connect data preparation, analysis, evaluation, and communication."),
        r("machine_learning", "Machine Learning", "technical", 70, 5, "high", "Model selection and evaluation are central to predictive work.", ("python", "data_science")),
        r("sql", "SQL", "technical", 70, 4, "high", "Structured data access is a frequent part of analytical work."),
        r("data_structures_algorithms", "Data Structures & Algorithms", "technical", 60, 3, "medium", "Efficient data handling supports reliable analysis."),
        r("communication", "Communication", "non_technical", 65, 4, "high", "Findings need to be explained to technical and non-technical partners."),
        r("critical_thinking", "Critical Thinking", "non_technical", 70, 4, "high", "Sound analysis requires checking assumptions and interpreting evidence."),
    )),
    CareerSpec("data_analyst", "Data Analyst", "Collects, queries, validates, and communicates data to support operational and business decisions.", (
        r("sql", "SQL", "technical", 75, 5, "high", "Queries are a common way to retrieve and summarize organizational data."),
        r("data_science", "Data Science", "technical", 65, 4, "high", "Data preparation and analytical reasoning support trustworthy findings."),
        r("python", "Python", "technical", 60, 3, "medium", "Python can automate repeatable analysis and data preparation."),
        r("communication", "Communication", "non_technical", 70, 5, "high", "Analysts must translate results into clear decisions and caveats."),
        r("attention_to_detail", "Attention to Detail", "non_technical", 75, 4, "high", "Careful checks help catch data quality and reporting errors."),
        r("critical_thinking", "Critical Thinking", "non_technical", 65, 3, "medium", "Interpreting patterns requires testing plausible explanations."),
    )),
    CareerSpec("machine_learning_engineer", "Machine Learning Engineer", "Builds, evaluates, and maintains software systems that use machine-learning models.", (
        r("python", "Python", "technical", 80, 5, "high", "Python is widely used in ML development and production tooling."),
        r("machine_learning", "Machine Learning", "technical", 80, 5, "high", "A strong understanding of model behavior is needed to build dependable systems."),
        r("data_structures_algorithms", "Data Structures & Algorithms", "technical", 70, 4, "high", "Efficient algorithms matter when training and serving models at scale."),
        r("oop", "Object-Oriented Programming", "technical", 65, 3, "medium", "Maintainable model code benefits from sound software design."),
        r("sql", "SQL", "technical", 60, 3, "medium", "Model pipelines often read structured training and evaluation data."),
        r("problem_solving", "Problem Solving", "non_technical", 70, 4, "high", "ML systems work requires diagnosing failures across data and software."),
        r("communication", "Communication", "non_technical", 60, 2, "low", "Clear coordination helps teams understand model constraints and trade-offs."),
    )),
    CareerSpec("ai_engineer", "AI Engineer", "Integrates AI and machine-learning capabilities into useful, reliable software products.", (
        r("python", "Python", "technical", 75, 5, "high", "Python supports experimentation and many AI application libraries."),
        r("machine_learning", "Machine Learning", "technical", 70, 4, "high", "Understanding model behavior helps select and evaluate AI approaches."),
        r("deep_learning", "Deep Learning", "technical", 70, 4, "high", "Neural methods underpin many modern language, vision, and speech systems."),
        r("nlp", "Natural Language Processing", "technical", 65, 4, "medium", "Language processing is a common AI product capability.", ("python", "machine_learning")),
        r("data_structures_algorithms", "Data Structures & Algorithms", "technical", 60, 3, "medium", "Core computing concepts help build efficient applications."),
        r("communication", "Communication", "non_technical", 60, 2, "low", "AI product work benefits from explaining limits and user impact."),
    )),
    CareerSpec("python_developer", "Python Developer", "Develops applications, services, automation, or data tools using Python.", (
        r("python", "Python", "technical", 80, 5, "high", "Python fluency is the central requirement for this role."),
        r("oop", "Object-Oriented Programming", "technical", 65, 4, "high", "Design fundamentals help organize larger Python codebases."),
        r("data_structures_algorithms", "Data Structures & Algorithms", "technical", 65, 4, "high", "Core structures and algorithms support correctness and performance."),
        r("sql", "SQL", "technical", 60, 3, "medium", "Many Python applications persist or query relational data."),
        r("problem_solving", "Problem Solving", "non_technical", 65, 3, "medium", "Developers translate requirements into tested solutions."),
        r("communication", "Communication", "non_technical", 60, 2, "low", "Clear collaboration helps clarify requirements and share implementation choices."),
    )),
    CareerSpec("full_stack_developer", "Full Stack Developer", "Builds user-facing web experiences and the server-side services that support them.", (
        r("javascript", "JavaScript", "technical", 75, 5, "high", "JavaScript is used across browser interfaces and many server stacks."),
        r("html", "HTML", "technical", 70, 4, "high", "Semantic document structure is foundational to web interfaces."),
        r("css", "CSS", "technical", 70, 4, "high", "Styling and responsive layout are essential for usable web interfaces."),
        r("react", "React", "technical", 65, 4, "high", "React is a common component framework for interactive interfaces.", ("javascript", "html", "css")),
        r("nodejs", "Node.js", "technical", 65, 4, "medium", "Node.js provides one option for JavaScript server-side development."),
        r("sql", "SQL", "technical", 60, 3, "medium", "Many full-stack products need structured data persistence."),
        r("communication", "Communication", "non_technical", 60, 2, "low", "Full-stack work often coordinates across product, design, and engineering."),
    )),
    CareerSpec("backend_developer", "Backend Developer", "Builds server-side APIs, business logic, integrations, and data access layers.", (
        r("python", "Python", "technical", 70, 4, "high", "Python is one common language for server-side services."),
        r("nodejs", "Node.js", "technical", 65, 3, "medium", "Node.js is a common runtime for API and service development."),
        r("sql", "SQL", "technical", 75, 5, "high", "Backend services frequently read and write relational data."),
        r("dbms", "Database Management Systems", "technical", 70, 5, "high", "Database fundamentals support reliable, consistent persistence."),
        r("computer_networks", "Computer Networks", "technical", 65, 4, "high", "Network concepts help diagnose API, protocol, and service behavior."),
        r("operating_systems", "Operating Systems", "technical", 60, 3, "medium", "Runtime and process knowledge supports service debugging."),
        r("oop", "Object-Oriented Programming", "technical", 60, 3, "medium", "Design principles help structure service code."),
        r("problem_solving", "Problem Solving", "non_technical", 65, 3, "medium", "Backend work involves tracing failures through multiple components."),
    )),
    CareerSpec("frontend_developer", "Frontend Developer", "Creates accessible, responsive, and interactive browser experiences.", (
        r("javascript", "JavaScript", "technical", 75, 5, "high", "JavaScript provides behavior and interaction in web browsers."),
        r("html", "HTML", "technical", 75, 5, "high", "Accessible interfaces start with meaningful document structure."),
        r("css", "CSS", "technical", 75, 5, "high", "Layout, styling, and responsive behavior rely on CSS."),
        r("react", "React", "technical", 70, 4, "high", "Component frameworks help organize interactive user interfaces.", ("javascript", "html", "css")),
        r("communication", "Communication", "non_technical", 60, 2, "low", "Frontend work benefits from collaboration with design and product teams."),
        r("attention_to_detail", "Attention to Detail", "non_technical", 65, 3, "medium", "Visual and interaction details affect usability and accessibility."),
    )),
    CareerSpec("software_engineer", "Software Engineer", "Designs, implements, tests, and maintains software systems with engineering practices.", (
        r("data_structures_algorithms", "Data Structures & Algorithms", "technical", 75, 5, "high", "Algorithmic reasoning supports robust solutions and technical interviews."),
        r("oop", "Object-Oriented Programming", "technical", 70, 4, "high", "Design and abstraction skills help structure maintainable software."),
        r("python", "Python", "technical", 65, 3, "medium", "A programming language skill supports implementation and automation."),
        r("java", "Java", "technical", 65, 3, "medium", "Java is used in many application and enterprise environments."),
        r("operating_systems", "Operating Systems", "technical", 60, 3, "medium", "OS concepts clarify processes, memory, and system behavior."),
        r("sql", "SQL", "technical", 60, 2, "low", "Many software systems depend on persistent structured data."),
        r("problem_solving", "Problem Solving", "non_technical", 70, 4, "high", "Engineering involves breaking down and resolving unfamiliar problems."),
        r("communication", "Communication", "non_technical", 65, 3, "medium", "Software is built collaboratively and requires clear technical discussion."),
    )),
    CareerSpec("cybersecurity_analyst", "Cybersecurity Analyst", "Monitors systems, investigates security events, and helps reduce organizational cyber risk.", (
        r("computer_networks", "Computer Networks", "technical", 75, 5, "high", "Network fundamentals help interpret traffic, services, and security signals."),
        r("operating_systems", "Operating Systems", "technical", 70, 5, "high", "System behavior and permissions are central to many security investigations."),
        r("python", "Python", "technical", 60, 3, "medium", "Scripting can help automate repeatable analysis tasks."),
        r("sql", "SQL", "technical", 55, 2, "low", "Basic query skills can support investigation of structured logs and records."),
        r("critical_thinking", "Critical Thinking", "non_technical", 70, 4, "high", "Investigations require weighing evidence and testing alternative explanations."),
        r("attention_to_detail", "Attention to Detail", "non_technical", 75, 5, "high", "Small indicators and careful documentation matter during analysis."),
        r("communication", "Communication", "non_technical", 65, 3, "medium", "Analysts communicate findings and recommended actions clearly."),
    )),
)

CAREER_BY_ID = {career.career_id: career for career in CAREERS}
ASSESSMENT_SKILL_NAMES = {
    "python": "Python", "java": "Java", "cpp": "C++", "javascript": "JavaScript",
    "html": "HTML", "css": "CSS", "react": "React", "nodejs": "Node.js",
    "sql": "SQL", "dbms": "DBMS", "machine_learning": "Machine Learning",
    "deep_learning": "Deep Learning", "data_science": "Data Science", "nlp": "NLP",
    "data_structures_algorithms": "Data Structures & Algorithms",
    "operating_systems": "Operating Systems", "computer_networks": "Computer Networks",
    "oop": "Object-Oriented Programming",
}
SOFT_SKILL_KEYS = {"communication", "critical_thinking", "attention_to_detail", "problem_solving"}
PROFILE_SKILL_ALIASES = {
    "data_structures_algorithms": ("DSA", "Data Structures and Algorithms"),
    "computer_networks": ("Networks", "Computer Networking"),
    "operating_systems": ("OS",),
    "machine_learning": ("ML",),
    "deep_learning": ("DL",),
    "nlp": ("Natural Language Processing",),
    "oop": ("OOP", "Object Oriented Programming"),
    "dbms": ("Database Management Systems",),
    "nodejs": ("Node JS",),
}
