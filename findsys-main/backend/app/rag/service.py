"""Source ingestion, hybrid retrieval, and roadmap-aware answer generation."""

from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import math
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import current_app
from sqlalchemy import select, text

from ..extensions import db
from ..models.assessment import AssessmentAttempt, AssessmentResult
from ..models.learning_path import LearningPath
from ..models.rag import RagChunk, RagSource
from ..models.skill_gap import SkillGapAnalysis
from ..services.roadmap_engine import roadmap_skill_keys
from .provider import (
    RagProviderError, embed_texts, embedding_model_name, generate_answer,
    generate_roadmap_plan as generate_plan_response,
)
from .sources import SOURCES, SourceSpec

EMBEDDING_BATCH_SIZE = 16


class RagError(RuntimeError):
    """Raised for invalid source documents or unusable retrieval results."""


class _TextExtractor(HTMLParser):
    _ignored_tags = {"script", "style", "noscript", "svg", "header", "footer", "nav"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._element_stack = []
        self._title_depth = 0
        self.title_parts = []
        self.text_parts = []

    def handle_starttag(self, tag, _attrs):
        attributes = dict(_attrs)
        hidden = (
            tag in self._ignored_tags
            or "hidden" in attributes
            or attributes.get("aria-hidden", "").casefold() == "true"
        )
        self._element_stack.append((tag, hidden))
        if hidden:
            self._ignored_depth += 1
        if tag == "title":
            self._title_depth += 1
        if tag in {"p", "h1", "h2", "h3", "li", "pre", "blockquote"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        for index in range(len(self._element_stack) - 1, -1, -1):
            if self._element_stack[index][0] == tag:
                closed_elements = self._element_stack[index:]
                del self._element_stack[index:]
                self._ignored_depth -= sum(1 for _, hidden in closed_elements if hidden)
                break
        if tag == "title" and self._title_depth:
            self._title_depth -= 1
        if tag in {"p", "h1", "h2", "h3", "li", "pre", "blockquote"}:
            self.text_parts.append("\n")

    def handle_data(self, data):
        cleaned = " ".join(data.split())
        if not cleaned:
            return
        if self._title_depth:
            self.title_parts.append(cleaned)
        if not self._ignored_depth:
            self.text_parts.append(cleaned + " ")


class _SameHostRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        old = urlparse(request.full_url)
        new = urlparse(new_url)
        if new.scheme != "https" or new.hostname != old.hostname:
            raise RagError("A learning source redirected outside its approved HTTPS host.")
        return super().redirect_request(request, response, code, message, headers, new_url)


def initialize_search_index():
    if db.engine.dialect.name != "sqlite":
        return
    db.session.execute(text(
        "CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunk_search "
        "USING fts5(chunk_id UNINDEXED, content, tokenize='unicode61')"
    ))
    db.session.commit()


def extract_html(html):
    parser = _TextExtractor()
    parser.feed(html)
    title = " ".join(parser.title_parts).strip()
    content = re.sub(r"[ \t]+\n", "\n", "".join(parser.text_parts))
    content = re.sub(r"\n{3,}", "\n\n", content)
    return title, content.strip()


def extract_markdown(markdown):
    frontmatter = ""
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?", markdown, flags=re.DOTALL)
    if match:
        frontmatter = match.group(1)
        markdown = markdown[match.end():]
    title_match = re.search(r"(?m)^title:\s*(.*?)\s*$", frontmatter)
    title = title_match.group(1).strip().strip("\"'") if title_match else ""
    markdown = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", markdown)
    markdown = re.sub(r"\{/\*.*?\*/\}", "", markdown, flags=re.DOTALL)
    extracted_title, content = extract_html(markdown)
    return title or extracted_title, content


def chunk_text(content, max_chars=1400, overlap_paragraphs=1):
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in content.splitlines()]
    paragraphs = [part for part in paragraphs if part]
    chunks = []
    current = []
    current_length = 0
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(" ".join(current))
                current, current_length = [], 0
            chunks.extend(
                paragraph[start:start + max_chars]
                for start in range(0, len(paragraph), max_chars - 160)
            )
            continue
        addition = len(paragraph) + (1 if current else 0)
        if current and current_length + addition > max_chars:
            chunks.append(" ".join(current))
            overlap = current[-overlap_paragraphs:] if overlap_paragraphs else []
            overlap_length = sum(len(part) for part in overlap) + max(0, len(overlap) - 1)
            current = overlap if overlap_length + len(paragraph) + 1 <= max_chars else []
            current_length = sum(len(part) for part in current) + max(0, len(current) - 1)
        current.append(paragraph)
        current_length += len(paragraph) + (1 if len(current) > 1 else 0)
    if current:
        chunks.append(" ".join(current))
    return [chunk for chunk in chunks if len(chunk) >= 80]


def _fetch_source(spec: SourceSpec):
    parsed = urlparse(spec.url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RagError("Only fixed HTTPS learning sources can be synchronized.")
    request = Request(
        spec.url,
        headers={"User-Agent": "OrbitLearningRAG/1.0 (curated documentation index)"},
    )
    opener = build_opener(_SameHostRedirectHandler())
    try:
        with opener.open(request, timeout=20) as response:
            content_type = response.headers.get_content_type()
            if content_type not in {"text/html", "text/plain", "text/markdown"}:
                raise RagError("The approved learning source returned an unsupported content type.")
            body = response.read(current_app.config["RAG_MAX_SOURCE_BYTES"] + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise RagError(f"Could not fetch approved source {spec.url}.") from error
    if len(body) > current_app.config["RAG_MAX_SOURCE_BYTES"]:
        raise RagError("The approved learning source exceeded the configured size limit.")
    try:
        html = body.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
    except LookupError:
        html = body.decode("utf-8", errors="replace")
    title, content = (
        extract_html(html) if content_type == "text/html" else extract_markdown(html)
    )
    if len(content) < 100:
        raise RagError("The approved learning source contained too little readable text.")
    return title or spec.title, content


def _upsert_source(spec, title, chunks, content_hash, embeddings, model_name):
    now = datetime.now(timezone.utc)
    source = db.session.scalar(select(RagSource).where(RagSource.url == spec.url))
    if source is None:
        source = RagSource(
            url=spec.url,
            title=title[:300],
            source_domain=urlparse(spec.url).hostname or "",
            skill_tags=list(spec.skills),
            license_name=spec.license_name,
            license_url=spec.license_url,
        )
        db.session.add(source)
        db.session.flush()
    else:
        old_chunk_ids = [row[0] for row in db.session.execute(
            select(RagChunk.id).where(RagChunk.source_id == source.id)
        )]
        if db.engine.dialect.name == "sqlite":
            for chunk_id in old_chunk_ids:
                db.session.execute(
                    text("DELETE FROM rag_chunk_search WHERE chunk_id = :chunk_id"),
                    {"chunk_id": str(chunk_id)},
                )
        source.chunks.clear()
        db.session.flush()
        source.title = title[:300]
        source.source_domain = urlparse(spec.url).hostname or ""
        source.skill_tags = list(spec.skills)
        source.license_name = spec.license_name
        source.license_url = spec.license_url
    source.content_hash = content_hash
    source.last_synced_at = now
    source.sync_error = None
    for index, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        record = RagChunk(
            source=source,
            chunk_index=index,
            content=chunk,
            content_hash=sha256(chunk.encode("utf-8")).hexdigest(),
            embedding=embedding,
            embedding_model=model_name,
        )
        db.session.add(record)
        db.session.flush()
        if db.engine.dialect.name == "sqlite":
            db.session.execute(
                text("INSERT INTO rag_chunk_search (chunk_id, content) VALUES (:id, :content)"),
                {"id": str(record.id), "content": chunk},
            )
    db.session.commit()


def sync_sources():
    """Refresh each allowlisted document; raise on provider or database errors."""
    model_name = embedding_model_name()
    results = []
    for spec in SOURCES:
        try:
            title, content = _fetch_source(spec)
            content_hash = sha256(content.encode("utf-8")).hexdigest()
            existing = db.session.scalar(select(RagSource).where(RagSource.url == spec.url))
            model_matches = existing and bool(existing.chunks) and all(
                chunk.embedding_model == model_name for chunk in existing.chunks
            )
            if existing and existing.content_hash == content_hash and model_matches:
                existing.title = title[:300]
                existing.last_synced_at = datetime.now(timezone.utc)
                existing.sync_error = None
                db.session.commit()
                results.append({"url": spec.url, "status": "unchanged"})
                continue
            chunks = chunk_text(content)
            if not chunks:
                raise RagError("The approved learning source did not contain indexable paragraphs.")
            embeddings = []
            for start in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
                embeddings.extend(embed_texts(
                    chunks[start:start + EMBEDDING_BATCH_SIZE],
                    task_type="RETRIEVAL_DOCUMENT",
                ))
            if any(len(vector) != len(embeddings[0]) for vector in embeddings):
                raise RagProviderError("The embedding service returned inconsistent vector dimensions.")
            _upsert_source(spec, title, chunks, content_hash, embeddings, model_name)
            results.append({"url": spec.url, "status": "indexed", "chunks": len(chunks)})
        except Exception as error:
            db.session.rollback()
            source = db.session.scalar(select(RagSource).where(RagSource.url == spec.url))
            if source:
                source.sync_error = str(error)[:500]
                db.session.commit()
            raise
    approved_urls = [spec.url for spec in SOURCES]
    retired_sources = db.session.scalars(
        select(RagSource).where(RagSource.url.notin_(approved_urls))
    ).all()
    for source in retired_sources:
        if db.engine.dialect.name == "sqlite":
            for chunk in source.chunks:
                db.session.execute(
                    text("DELETE FROM rag_chunk_search WHERE chunk_id = :chunk_id"),
                    {"chunk_id": str(chunk.id)},
                )
        db.session.delete(source)
    if retired_sources:
        db.session.commit()
    return results


def _normalized_vector(vector):
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else []


def cosine_similarity(left, right):
    if not left or len(left) != len(right):
        return 0.0
    left = _normalized_vector(left)
    right = _normalized_vector(right)
    return sum(a * b for a, b in zip(left, right)) if left and right else 0.0


def _fts_query(question):
    terms = re.findall(r"[\w]+", question, flags=re.UNICODE)
    terms = list(dict.fromkeys(term for term in terms if len(term) > 1))[:24]
    return " OR ".join(f'"{term}"' for term in terms)


def retrieve(question, limit=3):
    query_vector = embed_texts([question])[0]
    model_name = embedding_model_name()
    chunks = db.session.scalars(
        select(RagChunk).where(RagChunk.embedding_model == model_name)
    ).all()
    if not chunks:
        return []
    lexical_ranks = {}
    query = _fts_query(question) if db.engine.dialect.name == "sqlite" else ""
    if query:
        rows = db.session.execute(
            text(
                "SELECT chunk_id, bm25(rag_chunk_search) AS rank "
                "FROM rag_chunk_search WHERE rag_chunk_search MATCH :query "
                "ORDER BY rank LIMIT 100"
            ),
            {"query": query},
        )
        lexical_ranks = {int(row.chunk_id): index for index, row in enumerate(rows)}
    scored = []
    for chunk in chunks:
        similarity = cosine_similarity(query_vector, chunk.embedding or [])
        lexical = 1 / (1 + lexical_ranks[chunk.id]) if chunk.id in lexical_ranks else 0
        score = similarity * 0.85 + lexical * 0.15
        if score >= 0.2:
            scored.append((score, chunk))
    scored.sort(key=lambda result: (-result[0], result[1].id))
    results = []
    for score, chunk in scored[:limit]:
        source = chunk.source
        results.append({
            "score": round(score, 4),
            "content": chunk.content,
            "title": source.title,
            "url": source.url,
            "license": source.license_name,
            "license_url": source.license_url,
            "skills": source.skill_tags or [],
        })
    return results


def _is_personal_learning_question(question):
    personal_pronoun = re.search(
        r"\b(?:my|mine|i|me)\b",
        question,
        flags=re.IGNORECASE,
    )
    personal_scope = re.search(
        r"\b(?:my|mine|i|me|learning path|learning plan|roadmap)\b",
        question,
        flags=re.IGNORECASE,
    )
    personal_intent = re.search(
        r"\b(?:lack\w*|weak\w*|gap\w*|miss\w*|deficien\w*|improv\w*|focus\w*|"
        r"priorit\w*|next|progress|behind|struggl\w*|work\s+on|need\w*|"
        r"wrong|issue\w*|status|score\w*|accuracy|proficien\w*|assessment\w*|"
        r"quiz|test\s+result|statistic\w*|trend\w*)\b",
        question,
        flags=re.IGNORECASE,
    )
    personal_plan = personal_pronoun and re.search(
        r"\b(?:roadmap|learning path|learning plan|skill gaps?)\b",
        question,
        flags=re.IGNORECASE,
    )
    return bool((personal_scope and personal_intent) or personal_plan)


def _is_personal_gap_overview_question(question):
    return bool(re.search(
        r"\b(?:lack\w*|weak\w*|gap\w*|miss\w*|deficien\w*|improv\w*|struggl\w*)\b",
        question,
        flags=re.IGNORECASE,
    ))


def _is_personal_assessment_question(question):
    return bool(
        re.search(r"\b(?:my|mine|i|me)\b", question, flags=re.IGNORECASE)
        and re.search(
            r"\b(?:score\w*|accuracy|proficien\w*|assessment\w*|quiz|test|"
            r"result\w*|statistic\w*|trend\w*|topic performance)\b",
            question,
            flags=re.IGNORECASE,
        )
    )


def _completed_baseline_results(profile):
    results = db.session.scalars(
        select(AssessmentResult)
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .where(
            AssessmentAttempt.student_id == profile.id,
            AssessmentAttempt.status == "submitted",
            AssessmentAttempt.is_practice.is_(False),
            AssessmentResult.time_expired.is_(False),
        )
        .order_by(AssessmentResult.created_at.desc(), AssessmentResult.id.desc())
        .limit(100)
    )
    return [
        result for result in results
        if len(result.attempt.answers) == result.attempt.target_question_count
        and result.correct_count + result.incorrect_count == result.attempt.target_question_count
    ]


def _learner_context(profile):
    path = db.session.scalar(
        select(LearningPath)
        .where(LearningPath.student_id == profile.id, LearningPath.status == "active")
        .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
        .limit(1)
    )
    latest_analysis = db.session.scalar(
        select(SkillGapAnalysis)
        .where(SkillGapAnalysis.student_id == profile.id)
        .order_by(SkillGapAnalysis.created_at.desc(), SkillGapAnalysis.id.desc())
        .limit(1)
    )
    analysis = latest_analysis or (path.source_analysis if path else None)
    assessment_results = _completed_baseline_results(profile)
    latest_by_skill = {}
    for result in assessment_results:
        latest_by_skill.setdefault(result.attempt.skill_key, result)
    lines = [
        "Account-scoped learning context from saved application records.",
        "Metric scope: skill-level scores describe the whole assessment for that skill; "
        "topic-level scores apply only to that topic. Never report a topic score as a "
        "whole-skill score.",
    ]
    focus_skills = []
    gap_items = []
    roadmap_items = []
    weak_topics = []
    assessment_changes = []
    if latest_by_skill:
        latest_scores = list(latest_by_skill.values())
        average_accuracy = sum(result.accuracy for result in latest_scores) / len(latest_scores)
        lines.append(
            f"Completed baseline assessment summary: {len(latest_scores)} skills have "
            f"current results; mean accuracy across each skill's latest result is "
            f"{average_accuracy:.2f}%. This is descriptive, not a certification."
        )
        for result in latest_scores[:12]:
            history = [
                prior for prior in assessment_results
                if prior.attempt.skill_key == result.attempt.skill_key
            ]
            change = ""
            if len(history) > 1:
                delta = result.accuracy - history[1].accuracy
                change = f"; {delta:+.2f} percentage points from the prior result"
                assessment_changes.append({
                    "skill": result.attempt.skill_name,
                    "percentage_points": round(delta, 2),
                })
            lines.append(
                    f"- Skill-level baseline score - {result.attempt.skill_name}: "
                    f"{result.accuracy:.2f}% accuracy, "
                f"{result.proficiency}{change}."
            )
            for topic in result.topic_performance:
                if topic.accuracy < 70:
                    weak_topics.append({
                        "skill": result.attempt.skill_name,
                        "topic": topic.topic,
                        "accuracy": topic.accuracy,
                    })
        if weak_topics:
            lines.append("Topic-level results below 70% in the latest completed results:")
            for topic in weak_topics[:12]:
                lines.append(
                    f"- Topic-level score - {topic['skill']} / {topic['topic']}: "
                    f"{topic['accuracy']:.2f}%."
                )
    if path:
        lines.append(
            f"Active roadmap: {path.title}; career goal: {path.career_goal or 'not specified'}."
        )
        pending_items = [item for item in path.items if item.status != "completed"]
        if pending_items:
            lines.append("Incomplete roadmap items:")
            for item in pending_items[:20]:
                skill = item.target_skill or item.title
                focus_skills.append(skill)
                roadmap_items.append({
                    "skill": skill,
                    "title": item.title,
                    "progress_percent": item.progress_percent,
                    "assessment_status": item.assessment_status,
                    "priority_class": item.priority_class,
                })
                lines.append(
                    f"- {skill}: {item.priority_class or 'priority not recorded'}; "
                    f"assessment status {item.assessment_status or 'not recorded'}; "
                    f"progress {item.progress_percent}%."
                )
    if path and analysis and path.source_analysis_id != analysis.id:
        lines.append(
            "The latest skill-gap analysis is newer than the active roadmap; use the "
            "analysis for current gaps and the roadmap only for saved progress."
        )
    if analysis:
        if not path:
            lines.append(
                "No active roadmap exists; this analysis can identify skill gaps, but "
                "there is no roadmap progress to report."
            )
        lines.append(
            f"Latest saved skill-gap analysis: {analysis.career_title_snapshot}; "
            f"{analysis.assessed_requirement_count} of {analysis.total_requirement_count} "
            "requirements have current assessment evidence."
        )
        attention_rows = [
            row for row in sorted(analysis.results, key=lambda result: result.priority_rank)
            if row.assessment_status != "current"
            or row.priority_class != "Skill Meets Requirement"
        ]
        if attention_rows:
            lines.append("Requirements needing attention, in saved priority order:")
            for row in attention_rows[:20]:
                focus_skills.append(row.skill_name)
                state = (
                    "assessment evidence needed"
                    if row.assessment_status in {"assessment_required", "reassessment_required"}
                    else row.priority_class
                )
                gap_topics = [
                    topic.get("topic")
                    for topic in (row.topic_performance or [])
                    if isinstance(topic, dict)
                    and topic.get("topic")
                    and isinstance(topic.get("accuracy"), (int, float))
                    and topic["accuracy"] < 70
                ][:3]
                gap_items.append({
                    "skill": row.skill_name,
                    "state": state,
                    "weak_topics": gap_topics,
                    "next_action": row.next_action or "",
                    "assessment_needed": row.assessment_status in {
                        "assessment_required", "reassessment_required",
                    },
                })
                details = f"- {row.skill_name}: {state}."
                if gap_topics:
                    details += f" Lower-performing topics: {', '.join(gap_topics)}."
                if row.next_action:
                    details += f" Next action: {row.next_action[:220]}"
                lines.append(details)
        else:
            lines.append("The latest analysis records no unmet or unassessed requirements.")
    elif path:
        lines.append(
            "No linked skill-gap snapshot is available; use only the roadmap items above "
            "and do not infer assessment weaknesses."
        )
    else:
        lines.append(
            "No saved skill-gap analysis or active roadmap is available. Do not infer "
            "personal weaknesses; tell the learner to complete assessments and run "
            "Skill Gap Analysis before generating a roadmap."
        )
    return {
        "prompt": "\n".join(lines),
        "focus_skills": list(dict.fromkeys(focus_skills))[:20],
        "has_personal_data": bool(path or analysis),
        "has_assessment_data": bool(assessment_results),
        "has_analysis": bool(analysis),
        "assessment_skill_count": len(latest_by_skill),
        "assessment_average_accuracy": round(
            sum(result.accuracy for result in latest_by_skill.values()) / len(latest_by_skill), 2
        ) if latest_by_skill else None,
        "assessment_scores": [
            {
                "skill": result.attempt.skill_name,
                "accuracy": result.accuracy,
                "proficiency": result.proficiency,
            }
            for result in list(latest_by_skill.values())[:12]
        ],
        "assessment_changes": assessment_changes[:12],
        "weak_topics": weak_topics[:12],
        "analysis_career": analysis.career_title_snapshot if analysis else None,
        "assessed_requirement_count": analysis.assessed_requirement_count if analysis else 0,
        "total_requirement_count": analysis.total_requirement_count if analysis else 0,
        "gap_items": gap_items,
        "roadmap_title": path.title if path else None,
        "roadmap_items": roadmap_items,
        "roadmap_completed_count": sum(item.status == "completed" for item in path.items) if path else 0,
        "roadmap_item_count": len(path.items) if path else 0,
        "analysis_is_newer_than_roadmap": bool(
            path and analysis and path.source_analysis_id != analysis.id
        ),
    }


def _personal_gap_overview(context):
    if not context["has_personal_data"] and not context["has_assessment_data"]:
        return (
            "I can't identify your personal skill gaps yet because there is no saved "
            "skill-gap analysis or active roadmap. Complete the relevant assessments, "
            "run Skill Gap Analysis for your career goal, then generate a roadmap. "
            "I won't guess where you are lacking."
        )
    if not context["has_analysis"]:
        if not context["roadmap_title"]:
            answer = []
            if context["has_assessment_data"]:
                answer.append(
                    f"You have completed baseline assessments for "
                    f"{context['assessment_skill_count']} skills. Their latest-result "
                    f"mean accuracy is {context['assessment_average_accuracy']}%."
                )
            answer.append(
                "There is no saved skill-gap analysis or active roadmap yet, so I "
                "can't map these scores to career requirements or claim career gaps."
            )
            return "\n".join(answer)
        pending = context["roadmap_items"]
        answer = [
            f"Your active roadmap is {context['roadmap_title']}, but it has no linked "
            "skill-gap analysis, so I can't claim these steps are measured weaknesses."
        ]
        if pending:
            answer.append("Incomplete roadmap steps:")
            answer.extend(
                f"- {item['title']} ({item['progress_percent']}% complete)"
                for item in pending
            )
        return "\n".join(answer)

    career = context["analysis_career"] or "your selected career"
    answer = [
        f"Based on your latest saved skill-gap analysis for {career}, "
        f"{context['assessed_requirement_count']} of "
        f"{context['total_requirement_count']} requirements have current assessment evidence."
    ]
    gaps = context["gap_items"]
    if gaps:
        answer.append("Areas needing attention, in priority order:")
        answer.extend(
            f"- {item['skill']}: {item['state']}"
            + (f"; focus topics: {', '.join(item['weak_topics'])}" if item["weak_topics"] else "")
            + (f"; next action: {item['next_action']}" if item["next_action"] else "")
            for item in gaps
        )
    else:
        answer.append("No unmet or unassessed requirements are recorded in this analysis.")
    if any(item["assessment_needed"] for item in gaps):
        answer.append(
            "Assessment Required means evidence is missing or stale, not that the skill "
            "was measured as weak."
        )
    if context["roadmap_title"]:
        answer.append(
            f"Active roadmap: {context['roadmap_title']} "
            f"({context['roadmap_completed_count']} of {context['roadmap_item_count']} "
            "steps completed)."
        )
        if context["analysis_is_newer_than_roadmap"]:
            answer.append(
                "The analysis is newer than this roadmap; use it for current gaps and "
                "the roadmap only for progress."
            )
    else:
        answer.append(
            "There is no active roadmap, so this reports saved skill gaps but not "
            "roadmap progress. Generate a roadmap to track learning progress."
        )
    return "\n".join(answer)


def _personal_advice_context(context):
    lines = [
        "Account-scoped program context for personalized advice.",
        "Numerical assessment scores are intentionally omitted. Do not estimate or "
        "state scores; use only the saved priorities and topics below.",
    ]
    if context["analysis_career"]:
        lines.append(f"Selected career analysis: {context['analysis_career']}.")
    if context["roadmap_title"]:
        lines.append(f"Active roadmap: {context['roadmap_title']}.")
        if context["analysis_is_newer_than_roadmap"]:
            lines.append(
                "The latest analysis is newer than the active roadmap; use analysis "
                "priorities for recommendations and roadmap items only for progress."
            )
        pending = [
            item for item in context["roadmap_items"]
            if item["assessment_status"] != "completed"
        ]
        if pending:
            lines.append("Incomplete roadmap items:")
            lines.extend(
                f"- {item['skill']}: {item['priority_class'] or 'priority not recorded'}; "
                f"assessment status {item['assessment_status'] or 'not recorded'}."
                for item in pending[:12]
            )
    if context["gap_items"]:
        lines.append("Saved career priorities:")
        for item in context["gap_items"][:12]:
            details = f"- {item['skill']}: {item['state']}."
            if item["weak_topics"]:
                details += f" Review topics: {', '.join(item['weak_topics'])}."
            if item["next_action"]:
                details += f" Suggested next action: {item['next_action'][:220]}"
            lines.append(details)
    if context["weak_topics"]:
        lines.append("Lower-performing topics from the latest baseline results:")
        lines.extend(
            f"- {item['skill']} / {item['topic']}."
            for item in context["weak_topics"][:12]
        )
    if context["assessment_scores"] and not context["has_analysis"]:
        skills = ", ".join(row["skill"] for row in context["assessment_scores"])
        lines.append(
            f"Completed baseline assessments exist for: {skills}. No saved career "
            "analysis is available, so do not claim these skills are career gaps."
        )
    if not context["has_personal_data"] and not context["has_assessment_data"]:
        lines.append(
            "No saved analysis, roadmap, or baseline assessments are available; do "
            "not infer learner weaknesses."
        )
    return "\n".join(lines)


def _personal_assessment_overview(context):
    if not context["has_assessment_data"]:
        return (
            "There are no completed baseline assessment results to summarize yet. "
            "Practice attempts are excluded from readiness statistics; complete a "
            "baseline assessment to establish measured evidence."
        )
    answer = [
        f"Your latest completed baseline assessments cover "
        f"{context['assessment_skill_count']} skills, with a mean accuracy of "
        f"{context['assessment_average_accuracy']}% across each skill's latest result."
    ]
    answer.extend(
        f"- Whole-skill baseline - {row['skill']}: {row['accuracy']:.2f}% "
        f"({row['proficiency']})."
        for row in context["assessment_scores"]
    )
    if context["assessment_changes"]:
        answer.append("Change from the previous completed baseline for retested skills:")
        answer.extend(
            f"- {row['skill']}: {row['percentage_points']:+.2f} percentage points."
            for row in context["assessment_changes"]
        )
    if context["weak_topics"]:
        answer.append("Topic-level results below 70% in the latest results:")
        answer.extend(
            f"- Topic-level score - {row['skill']} / {row['topic']}: "
            f"{row['accuracy']:.2f}%."
            for row in context["weak_topics"]
        )
    else:
        answer.append("No latest-result topic is below 70%.")
    answer.append(
        "Accuracy is awarded marks divided by available marks on served questions. "
        "Practice attempts are not included in these readiness statistics."
    )
    return "\n".join(answer)


def _planner_text(value, field, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise RagProviderError(
            f"The language model returned an invalid {field} in the learning plan."
        )
    return value.strip()


def generate_rag_learning_plan(goal, career, analysis, settings):
    keys = roadmap_skill_keys(analysis)
    rows_by_key = {row.skill_key: row for row in analysis.results}
    requirements = []
    for key in keys:
        row = rows_by_key[key]
        weak_topics = [
            item.get("topic")
            for item in (row.topic_performance or [])
            if isinstance(item, dict)
            and item.get("topic")
            and isinstance(item.get("accuracy"), (int, float))
            and item["accuracy"] < 70
        ][:4]
        requirements.append({
            "skill_key": row.skill_key,
            "skill_name": row.skill_name,
            "priority": row.priority_class,
            "assessment_evidence": (
                "current" if row.assessment_status == "current"
                else "assessment required"
            ),
            "focus_topics": weak_topics,
            "next_action": (row.next_action or "")[:400],
            "prerequisites": row.dependencies or [],
        })

    retrieval_query = " ".join([
        goal,
        career.title,
        *(row["skill_name"] for row in requirements),
        *(topic for row in requirements for topic in row["focus_topics"]),
    ])
    retrieved = retrieve(retrieval_query, limit=6)
    grouped = {}
    for reference in retrieved:
        group = grouped.setdefault(
            reference["url"],
            {**reference, "passages": []},
        )
        group["passages"].append(reference["content"])
    references = list(grouped.values())[:3]
    if not references:
        raise RagError(
            "The approved learning library has no relevant indexed sources for this "
            "goal. Ask an administrator to sync the source library, then try again."
        )

    source_context = "\n\n".join(
        f"[{index}] {reference['title']} ({reference['url']})\n"
        + "\n".join(f"- {passage}" for passage in reference["passages"][:2])
        for index, reference in enumerate(references, 1)
    )
    result = generate_plan_response(
        goal=goal,
        career={"career_id": career.id, "title": career.title},
        settings=settings,
        requirements=requirements,
        context=source_context,
    )
    summary = _planner_text(result.get("summary"), "summary", 800)
    returned_modules = result.get("modules")
    if not isinstance(returned_modules, list) or len(returned_modules) != len(keys):
        raise RagProviderError(
            "The language model did not return a complete learning plan."
        )
    modules = {}
    for module in returned_modules:
        if not isinstance(module, dict):
            raise RagProviderError("The language model returned an invalid plan module.")
        key = module.get("skill_key")
        if (
            not isinstance(key, str)
            or key not in rows_by_key
            or key not in keys
            or key in modules
        ):
            raise RagProviderError(
                "The language model changed or duplicated a required roadmap skill."
            )
        objectives = module.get("objectives")
        exercises = module.get("exercises")
        if not isinstance(objectives, list) or not 2 <= len(objectives) <= 4:
            raise RagProviderError(
                "The language model returned invalid learning objectives."
            )
        if not isinstance(exercises, list) or not 1 <= len(exercises) <= 2:
            raise RagProviderError(
                "The language model returned invalid practice exercises."
            )
        valid_objectives = [
            _planner_text(item, "objective", 300) for item in objectives
        ]
        valid_exercises = []
        for exercise in exercises:
            if not isinstance(exercise, dict):
                raise RagProviderError(
                    "The language model returned an invalid practice exercise."
                )
            valid_exercises.append({
                "title": _planner_text(exercise.get("title"), "exercise title", 120),
                "instructions": _planner_text(
                    exercise.get("instructions"), "exercise instructions", 600
                ),
                "expected_output": _planner_text(
                    exercise.get("expected_output"), "exercise output", 250
                ),
            })
        modules[key] = {
            "objectives": valid_objectives,
            "exercises": valid_exercises,
        }
    if set(modules) != set(keys):
        raise RagProviderError(
            "The language model omitted one or more required roadmap skills."
        )

    citation_ids = result.get("citation_ids")
    if not isinstance(citation_ids, list):
        raise RagProviderError("The language model returned invalid source citations.")
    cited_ids = {
        citation_id for citation_id in citation_ids
        if isinstance(citation_id, int)
        and not isinstance(citation_id, bool)
        and 1 <= citation_id <= len(references)
    }
    sources = [
        {
            "citation": index,
            "title": reference["title"],
            "url": reference["url"],
            "license": reference["license"],
            "license_url": reference["license_url"],
        }
        for index, reference in enumerate(references, 1)
        if not cited_ids or index in cited_ids
    ]
    return {
        "goal": goal,
        "summary": summary,
        "modules": modules,
        "sources": sources,
    }


def _answer_with_references(question, references, learner_context):
    grouped = {}
    for reference in references:
        group = grouped.setdefault(
            reference["url"],
            {**reference, "passages": []},
        )
        if reference.get("content") and reference["content"] not in group["passages"]:
            group["passages"].append(reference["content"])
    references = list(grouped.values())
    context = "\n\n".join(
        f"[{index}] {reference['title']} ({reference['url']})\n"
        + "\n".join(f"- {passage}" for passage in reference["passages"])
        for index, reference in enumerate(references, 1)
    )
    answer = generate_answer(question, context, learner_context)
    answer = re.sub(
        r"\[(\d+)\]",
        lambda match: match.group(0) if int(match.group(1)) <= len(references) else "",
        answer,
    )
    cited_numbers = {
        int(number)
        for number in re.findall(r"\[(\d+)\]", answer)
        if int(number) <= len(references)
    }
    if references and not cited_numbers:
        answer += "\n\nSources: " + ", ".join(
            f"[{index}]" for index in range(1, len(references) + 1)
        ) + "."
    return {
        "answer": answer,
        "sources": [
            {
                "citation": index,
                "title": item["title"],
                "url": item["url"],
                "license": item["license"],
                "license_url": item["license_url"],
            }
            for index, item in enumerate(references, 1)
        ],
    }


def answer_course_result(attempt, question, history=None):
    if not isinstance(question, str) or not question.strip():
        raise RagError("Enter a question about your stage result.")
    question = question.strip()
    if len(question) > current_app.config["RAG_MAX_QUESTION_LENGTH"]:
        raise RagError(
            f"Keep questions under {current_app.config['RAG_MAX_QUESTION_LENGTH']} characters."
        )
    if not isinstance(history, list) or len(history) > 12:
        raise RagError("Chat history must contain at most 12 messages.")
    for turn in history:
        if (
            not isinstance(turn, dict)
            or turn.get("role") not in {"user", "assistant"}
            or not isinstance(turn.get("content"), str)
            or len(turn["content"]) > 1000
        ):
            raise RagError("Each chat history entry must have a role and short text.")

    stage = attempt.enrollment.course_plan.stages[attempt.stage_index]
    result = attempt.review
    if attempt.status != "submitted" or not isinstance(result, dict):
        raise RagError("Submit the stage assessment before asking for result feedback.")

    weak_topics = result.get("weak_topics", [])
    topic_summary = "; ".join(
        f"{row['topic']}: {row['accuracy']}% "
        f"({row['correct_count']}/{row['question_count']} MCQs)"
        for row in result.get("topic_breakdown", [])
    ) or "No topic breakdown is available."
    coding = result.get("coding_review") or {}
    coding_score = (
        f"{coding['score']}/{coding['max_score']}"
        if isinstance(coding.get("score"), int)
        and not isinstance(coding.get("score"), bool)
        else "not assessed in this attempt"
    )
    learner_context = (
        f"Course: {attempt.enrollment.course_plan.title}. "
        f"Stage: {stage['title']}. Goal: {attempt.enrollment.goal}. "
        f"Overall stage score: {result.get('score_percent')}% "
        f"(pass mark {result.get('pass_percent')}%). "
        f"Strong and weak topic evidence: {topic_summary}. "
        f"Weaker MCQ topics: {', '.join(weak_topics) or 'none below the pass mark'}. "
        f"Coding score: {coding_score}. "
        f"Coding feedback: {coding.get('feedback', 'not available')}. "
        f"Coding strengths: {', '.join(coding.get('strengths', [])) or 'none recorded'}. "
        f"Coding improvements: {', '.join(coding.get('improvements', [])) or 'none recorded'}. "
        "This is the account-scoped result for the current learner. Explain strengths "
        "and areas to improve with topic-level scope; do not infer ability beyond "
        "this assessment. Use approved documentation excerpts for technical "
        "explanations and cite them."
    )
    query = " ".join([
        question,
        attempt.enrollment.goal,
        stage["title"],
        *stage["topics"],
        *weak_topics,
    ])
    references = retrieve(query, limit=6)
    if history:
        conversation = "\n".join(
            f"{turn['role'].title()}: {turn['content']}"
            for turn in history[-8:]
        )
        question = f"Conversation history (context only):\n{conversation}\n\nLatest question:\n{question}"
    return _answer_with_references(question, references, learner_context)


def answer_question(profile, question):
    if not isinstance(question, str) or not question.strip():
        raise RagError("Enter a learning question.")
    question = question.strip()
    if len(question) > current_app.config["RAG_MAX_QUESTION_LENGTH"]:
        raise RagError(
            f"Keep questions under {current_app.config['RAG_MAX_QUESTION_LENGTH']} characters."
        )
    learner_context = _learner_context(profile)
    personal_question = _is_personal_learning_question(question)
    if personal_question and not learner_context["has_personal_data"] and not learner_context["has_assessment_data"]:
        return {
            "answer": _personal_gap_overview(learner_context),
            "sources": [],
        }
    if personal_question and _is_personal_gap_overview_question(question):
        return {
            "answer": _personal_gap_overview(learner_context),
            "sources": [],
        }
    if personal_question and _is_personal_assessment_question(question):
        return {
            "answer": _personal_assessment_overview(learner_context),
            "sources": [],
        }
    retrieval_question = question
    if personal_question and learner_context["focus_skills"]:
        retrieval_question += "\nRelevant saved focus skills: " + ", ".join(
            learner_context["focus_skills"]
        )
    references = retrieve(retrieval_question)
    if not references and not personal_question:
        return {
            "answer": (
                "I could not find a sufficiently relevant excerpt in the approved "
                "learning sources, so I don't want to guess. Try a more specific "
                "question or ask the site administrator to sync the source library."
            ),
            "sources": [],
        }
    personalized_context = (
        _personal_advice_context(learner_context)
        if personal_question
        else "No learner-specific context is relevant to this technical question."
    )
    return _answer_with_references(question, references, personalized_context)
