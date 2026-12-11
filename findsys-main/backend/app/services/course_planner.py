"""RAG-grounded course generation, reuse, resource lookup, and syllabus export."""

from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app
from sqlalchemy.orm.attributes import flag_modified
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer,
)
from sqlalchemy import select

from ..extensions import db
from ..models.course import CoursePlanCache
from ..rag.provider import (
    RagProviderError, embed_texts, embedding_model_name,
    evaluate_course_code, generate_course_curriculum as generate_curriculum,
)
from ..rag.service import RagError, cosine_similarity, retrieve

YOUTUBE_API_ROOT = "https://www.googleapis.com/youtube/v3"
YOUTUBE_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
COURSE_CURRICULUM_VERSION = 2
COURSE_MCQ_COUNT = 20
COURSE_CODING_MAX_LENGTH = 12000


class CourseResourceError(RuntimeError):
    """Raised when an external course-resource provider cannot be queried."""


def _normalize_goal(goal):
    return " ".join(re.findall(r"[a-z0-9]+", goal.casefold()))


def _required_text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise RagProviderError(f"The course planner returned an invalid {label}.")
    return value.strip()


def has_current_course_assessments(stages):
    return (
        isinstance(stages, list)
        and 4 <= len(stages) <= 6
        and all(
            isinstance(stage, dict)
            and isinstance(stage.get("questions"), list)
            and len(stage["questions"]) == COURSE_MCQ_COUNT
            and isinstance(stage.get("coding_question"), dict)
            for stage in stages
        )
    )


def _cached_plan(goal, goal_embedding, model_name):
    normalized_goal = _normalize_goal(goal)
    cache_key = sha256(
        f"v{COURSE_CURRICULUM_VERSION}:{normalized_goal}".encode("utf-8")
    ).hexdigest()
    exact = db.session.scalar(
        select(CoursePlanCache).where(CoursePlanCache.cache_key == cache_key)
    )
    if exact:
        return exact, True

    candidates = db.session.execute(
        select(
            CoursePlanCache.id,
            CoursePlanCache.embedding,
            CoursePlanCache.embedding_model,
            CoursePlanCache.stages,
        )
        .where(CoursePlanCache.embedding_model == model_name)
        .order_by(CoursePlanCache.updated_at.desc())
        .limit(200)
    )
    best_id = None
    best_similarity = 0.90
    for candidate_id, embedding, embedding_model, stages in candidates:
        if embedding_model != model_name:
            continue
        if not has_current_course_assessments(stages):
            continue
        similarity = cosine_similarity(goal_embedding, embedding or [])
        if similarity > best_similarity:
            best_id, best_similarity = candidate_id, similarity
    if best_id is None:
        return None, False
    return db.session.get(CoursePlanCache, best_id), True


def _api_get(endpoint, params):
    request = Request(
        f"{YOUTUBE_API_ROOT}/{endpoint}?{urlencode(params)}",
        headers={"Accept": "application/json"},
    )
    try:
        with urlopen(
            request,
            timeout=min(current_app.config["RAG_REQUEST_TIMEOUT_SECONDS"], 20),
        ) as response:
            payload = json.loads(response.read(2 * 1024 * 1024 + 1))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise CourseResourceError(
            "YouTube search failed. Check the API key, quota, and server connection."
        ) from error
    if not isinstance(payload, dict) or payload.get("error"):
        raise CourseResourceError(
            "YouTube search returned an invalid response. Check the API key and quota."
        )
    return payload


def _duration_label(value):
    match = re.fullmatch(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
        value if isinstance(value, str) else "",
    )
    if not match:
        return ""
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    total_minutes = hours * 60 + minutes + (1 if seconds >= 30 else 0)
    return f"{total_minutes // 60}h {total_minutes % 60}m" if total_minutes >= 60 else f"{total_minutes}m"


def search_youtube_videos(query):
    api_key = current_app.config.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        return [], (
            "YouTube results are waiting for a server-side YouTube Data API key. "
            "The plan and approved website resources are still available."
        )

    search = _api_get("search", {
        "key": api_key,
        "part": "snippet",
        "type": "video",
        "q": query[:180],
        "maxResults": 8,
        "order": "relevance",
        "safeSearch": "strict",
        "videoDuration": "medium",
    })
    items = search.get("items")
    if not isinstance(items, list):
        raise CourseResourceError("YouTube search returned an invalid video list.")
    candidates = []
    for item in items:
        if not isinstance(item, dict):
            continue
        video_id = (item.get("id") or {}).get("videoId")
        snippet = item.get("snippet") or {}
        if not isinstance(video_id, str) or not YOUTUBE_VIDEO_ID.fullmatch(video_id):
            continue
        candidates.append((video_id, snippet))
    if not candidates:
        return [], None

    details = _api_get("videos", {
        "key": api_key,
        "part": "contentDetails,statistics",
        "id": ",".join(video_id for video_id, _ in candidates),
        "maxResults": min(50, len(candidates)),
    })
    detail_by_id = {
        row.get("id"): row
        for row in details.get("items", [])
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    terms = {
        word for word in re.findall(r"[a-z0-9]+", query.casefold())
        if len(word) > 2
    }
    videos = []
    for rank, (video_id, snippet) in enumerate(candidates):
        detail = detail_by_id.get(video_id, {})
        statistics = detail.get("statistics") or {}
        searchable_title = str(snippet.get("title", "")).casefold()
        title_terms = set(re.findall(r"[a-z0-9]+", searchable_title))
        videos.append({
            "video_id": video_id,
            "title": str(snippet.get("title", "Learning video"))[:240],
            "channel": str(snippet.get("channelTitle", "YouTube channel"))[:160],
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "thumbnail_url": (
                f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
            ),
            "published_at": str(snippet.get("publishedAt", ""))[:40],
            "duration": _duration_label(
                (detail.get("contentDetails") or {}).get("duration", "")
            ),
            "view_count": int(statistics["viewCount"])
            if str(statistics.get("viewCount", "")).isdigit() else None,
            "title_relevance": round(
                len(terms & title_terms) / max(len(terms), 1), 3
            ),
            "search_rank": rank,
        })
    videos.sort(
        key=lambda video: (
            -video["title_relevance"],
            video["search_rank"],
            -(video["view_count"] or 0),
        )
    )
    for video in videos:
        video.pop("search_rank")
    return videos[:4], None


def _validated_stages(curriculum, sources):
    raw_stages = curriculum.get("stages")
    if not isinstance(raw_stages, list) or not 4 <= len(raw_stages) <= 6:
        raise RagProviderError("The course planner did not return four to six stages.")
    source_by_id = {source["source_id"]: source for source in sources}
    try:
        pass_percent = float(current_app.config["COURSE_STAGE_PASS_PERCENT"])
    except (TypeError, ValueError) as error:
        raise RagError("COURSE_STAGE_PASS_PERCENT must be a number from 50 to 100.") from error
    if not 50 <= pass_percent <= 100:
        raise RagError("COURSE_STAGE_PASS_PERCENT must be from 50 to 100.")
    stages = []
    for index, raw in enumerate(raw_stages):
        if not isinstance(raw, dict):
            raise RagProviderError("The course planner returned an invalid stage.")
        stage_title = _required_text(raw.get("title"), "stage title", 160)
        stage_source_ids = raw.get("source_ids")
        if (
            not isinstance(stage_source_ids, list)
            or not stage_source_ids
            or any(
                isinstance(source_id, bool)
                or not isinstance(source_id, int)
                or source_id not in source_by_id
                for source_id in stage_source_ids
            )
        ):
            raise RagProviderError(
                f"Stage {index + 1} did not cite an approved learning source."
            )
        objectives = raw.get("objectives")
        topics = raw.get("topics")
        questions = raw.get("questions")
        hours = raw.get("estimated_hours")
        if not isinstance(objectives, list) or not 2 <= len(objectives) <= 4:
            raise RagProviderError("A course stage has invalid learning objectives.")
        if not isinstance(topics, list) or not 2 <= len(topics) <= 6:
            raise RagProviderError("A course stage has invalid topic coverage.")
        valid_topics = [
            _required_text(item, "learning topic", 120)
            for item in topics
        ]
        if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= 80:
            raise RagProviderError("A course stage has an invalid time estimate.")
        if not isinstance(questions, list) or len(questions) != COURSE_MCQ_COUNT:
            raise RagProviderError(
                f"Every course stage requires exactly {COURSE_MCQ_COUNT} multiple-choice questions."
            )

        valid_questions = []
        seen_prompts = set()
        for raw_question in questions:
            if not isinstance(raw_question, dict):
                raise RagProviderError("The course planner returned an invalid exam question.")
            prompt = _required_text(raw_question.get("prompt"), "exam question", 600)
            options = raw_question.get("options")
            correct = raw_question.get("correct_answer")
            if (
                not isinstance(options, list)
                or len(options) != 4
                or any(not isinstance(option, str) or not option.strip() or len(option) > 300 for option in options)
                or len({option.strip().casefold() for option in options}) != 4
                or not isinstance(correct, str)
                or correct not in {"A", "B", "C", "D"}
                or not isinstance(raw_question.get("difficulty"), str)
                or raw_question.get("difficulty") not in {"beginner", "intermediate", "advanced"}
                or prompt.casefold() in seen_prompts
            ):
                raise RagProviderError("A course exam question has invalid answer options.")
            seen_prompts.add(prompt.casefold())
            valid_questions.append({
                "topic": _required_text(raw_question.get("topic"), "exam topic", 120),
                "difficulty": raw_question["difficulty"],
                "prompt": prompt,
                "options": [option.strip() for option in options],
                "correct_answer": correct,
                "explanation": _required_text(
                    raw_question.get("explanation"), "answer explanation", 500
                ),
            })

        raw_coding_question = raw.get("coding_question")
        if not isinstance(raw_coding_question, dict):
            raise RagProviderError("Every course stage requires one coding question.")
        coding_topic = _required_text(
            raw_coding_question.get("topic"), "coding topic", 120
        )
        if coding_topic.casefold() not in {topic.casefold() for topic in valid_topics}:
            raise RagProviderError(
                "A coding question must assess one of its stage's listed topics."
            )
        requirements = raw_coding_question.get("requirements")
        rubric = raw_coding_question.get("rubric")
        if not isinstance(requirements, list) or not 2 <= len(requirements) <= 5:
            raise RagProviderError("A coding question has invalid requirements.")
        if not isinstance(rubric, list) or not 3 <= len(rubric) <= 5:
            raise RagProviderError("A coding question has an invalid grading rubric.")
        coding_question = {
            "topic": coding_topic,
            "language": _required_text(
                raw_coding_question.get("language"), "coding language", 50
            ),
            "prompt": _required_text(
                raw_coding_question.get("prompt"), "coding question", 1600
            ),
            "requirements": [
                _required_text(item, "coding requirement", 300)
                for item in requirements
            ],
            "rubric": [
                _required_text(item, "coding rubric item", 300)
                for item in rubric
            ],
        }

        stage_query = _required_text(raw.get("search_query"), "video search query", 180)
        stage = {
            "index": index,
            "title": stage_title,
            "summary": _required_text(raw.get("summary"), "stage summary", 600),
            "outcome": _required_text(raw.get("outcome"), "stage outcome", 300),
            "estimated_hours": hours,
            "objectives": [
                _required_text(item, "learning objective", 240)
                for item in objectives
            ],
            "topics": valid_topics,
            "sources": [
                {key: value for key, value in source_by_id[source_id].items() if key != "source_id"}
                for source_id in dict.fromkeys(stage_source_ids)
            ],
            "youtube_videos": [],
            "search_query": stage_query,
            "questions": valid_questions,
            "coding_question": coding_question,
            "pass_percent": pass_percent,
        }
        stages.append(stage)
    return stages


def _build_syllabus_pdf(plan):
    buffer = __import__("io").BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CourseTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#171717"),
        spaceAfter=12,
    )
    story = [
        Paragraph(escape(plan["title"]), title_style),
        Paragraph(escape(plan["summary"]), styles["BodyText"]),
        Spacer(1, 10),
        Paragraph(f"<b>Destination:</b> {escape(plan['destination'])}", styles["BodyText"]),
        Spacer(1, 14),
    ]
    if plan["resource_warnings"]:
        story.append(Paragraph(
            escape(" ".join(plan["resource_warnings"])),
            styles["Italic"],
        ))
        story.append(Spacer(1, 10))
    story.append(Paragraph(escape(plan["ranking_note"]), styles["Italic"]))
    story.append(Spacer(1, 14))
    for stage in plan["stages"]:
        story.append(Paragraph(
            f"Stage {stage['index'] + 1}: {escape(stage['title'])}",
            styles["Heading2"],
        ))
        story.append(Paragraph(escape(stage["summary"]), styles["BodyText"]))
        story.append(Paragraph(
            f"<b>Estimated effort:</b> {stage['estimated_hours']} hours"
            f" &nbsp;&nbsp; <b>Exam pass mark:</b> {stage['pass_percent']:.0f}%"
            f" &nbsp;&nbsp; <b>Exam:</b> {len(stage['questions'])} MCQs + 1 coding question",
            styles["BodyText"],
        ))
        story.append(Spacer(1, 6))
        for objective in stage["objectives"]:
            story.append(Paragraph(f"- {escape(objective)}", styles["BodyText"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            f"<b>Topics:</b> {escape(', '.join(stage['topics']))}",
            styles["BodyText"],
        ))
        story.append(Spacer(1, 5))
        story.append(Paragraph("<b>Recommended websites and references</b>", styles["Heading3"]))
        for source in stage["sources"]:
            safe_url = escape(source["url"], quote=True)
            safe_license_url = escape(source["license_url"], quote=True)
            story.append(Paragraph(
                f'<link href="{safe_url}" color="#171717">{escape(source["title"])}</link>'
                f' — <link href="{safe_license_url}" color="#5f5f5c">'
                f"License: {escape(source['license'])}</link>",
                styles["BodyText"],
            ))
        for video in stage["youtube_videos"]:
            safe_url = escape(video["url"], quote=True)
            story.append(Paragraph(
                f'<link href="{safe_url}" color="#171717">YouTube: '
                f"{escape(video['title'])}</link> — {escape(video['channel'])}",
                styles["BodyText"],
            ))
        story.append(Spacer(1, 14))
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=plan["title"][:120],
        author="Orbit Learning Planner",
    )
    document.build(story)
    return buffer.getvalue()


def build_stage_syllabus_pdf(plan, stage):
    stage_number = stage["index"] + 1
    stage_plan = {
        **plan,
        "title": f"{plan['title']} - Stage {stage_number}: {stage['title']}",
        "destination": stage["outcome"],
        "stages": [stage],
        "resource_warnings": [],
    }
    return _build_syllabus_pdf(stage_plan)


def _create_plan(goal, normalized_goal, cache_key, goal_embedding, model_name):
    references = retrieve(goal, limit=6)
    if not references:
        raise RagError(
            "The approved learning library has no relevant indexed sources for this "
            "goal. Sync approved sources before creating a grounded course plan."
        )
    grouped = {}
    for reference in references:
        source = grouped.setdefault(reference["url"], {
            "title": reference["title"],
            "url": reference["url"],
            "license": reference["license"],
            "license_url": reference["license_url"],
            "passages": [],
        })
        if reference["content"] not in source["passages"]:
            source["passages"].append(reference["content"])
    sources = [
        {"source_id": index, **source}
        for index, source in enumerate(grouped.values(), 1)
    ]
    curriculum = generate_curriculum(goal, sources)
    title = _required_text(curriculum.get("title"), "course title", 180)
    summary = _required_text(curriculum.get("summary"), "course summary", 1000)
    destination = _required_text(
        curriculum.get("destination"), "course destination", 300
    )
    stages = _validated_stages(curriculum, sources)

    warnings = []
    youtube_available = bool(current_app.config.get("YOUTUBE_API_KEY", "").strip())
    if not youtube_available:
        warnings.append(
            "YouTube search is not configured. Add YOUTUBE_API_KEY on the backend "
            "to show video recommendations."
        )
    else:
        for stage in stages:
            try:
                videos, warning = search_youtube_videos(
                    f"{stage['search_query']} {stage['title']}"
                )
                stage["youtube_videos"] = videos
                if warning:
                    warnings.append(warning)
            except CourseResourceError as error:
                warnings.append(str(error))
                break
        if not any(stage["youtube_videos"] for stage in stages) and not warnings:
            warnings.append("YouTube search found no matching videos for this course.")

    plan = {
        "title": title,
        "summary": summary,
        "destination": destination,
        "stages": stages,
        "youtube_available": (
            youtube_available
            and any(stage["youtube_videos"] for stage in stages)
            and not bool(warnings)
        ),
        "resource_warnings": list(dict.fromkeys(warnings)),
        "ranking_note": (
            "Videos are ranked by YouTube search relevance and title/topic match; "
            "view count is a popularity signal, not a guarantee of teaching quality."
        ),
    }
    cache = CoursePlanCache(
        cache_key=cache_key,
        normalized_goal=normalized_goal,
        embedding=goal_embedding,
        embedding_model=model_name,
        title=title,
        summary=summary,
        destination=destination,
        stages=stages,
        youtube_available=plan["youtube_available"],
        resource_warnings=plan["resource_warnings"],
    )
    cache.syllabus_pdf = _build_syllabus_pdf(plan)
    db.session.add(cache)
    db.session.flush()
    return cache, plan


def _refresh_cached_youtube(cache):
    if not current_app.config.get("YOUTUBE_API_KEY", "").strip():
        return
    missing_video_stage = any(
        not stage.get("youtube_videos") for stage in cache.stages
    )
    if not missing_video_stage:
        return
    warnings = []
    for stage in cache.stages:
        if stage.get("youtube_videos"):
            continue
        try:
            videos, warning = search_youtube_videos(
                f"{stage['search_query']} {stage['title']}"
            )
            stage["youtube_videos"] = videos
            if warning:
                warnings.append(warning)
        except CourseResourceError as error:
            warnings.append(str(error))
            break
    if not any(stage.get("youtube_videos") for stage in cache.stages) and not warnings:
        warnings.append("YouTube search found no matching videos for this cached course.")
    flag_modified(cache, "stages")
    cache.resource_warnings = list(dict.fromkeys(warnings))
    cache.youtube_available = (
        any(stage.get("youtube_videos") for stage in cache.stages)
        and not bool(warnings)
    )
    cache.updated_at = datetime.now(timezone.utc)
    cached_plan = {
        "title": cache.title,
        "summary": cache.summary,
        "destination": cache.destination,
        "stages": cache.stages,
        "youtube_available": cache.youtube_available,
        "resource_warnings": cache.resource_warnings,
        "ranking_note": (
            "Videos are ranked by YouTube search relevance and title/topic match; "
            "view count is a popularity signal, not a guarantee of teaching quality."
        ),
    }
    cache.syllabus_pdf = _build_syllabus_pdf(cached_plan)


def get_or_create_course_plan(goal):
    normalized_goal = _normalize_goal(goal)
    if len(normalized_goal) < 3:
        raise RagError("Describe a specific learning goal before creating a course.")
    goal_embedding = embed_texts([goal])[0]
    model_name = embedding_model_name()
    cache_key = sha256(
        f"v{COURSE_CURRICULUM_VERSION}:{normalized_goal}".encode("utf-8")
    ).hexdigest()
    cached, reused = _cached_plan(goal, goal_embedding, model_name)
    if cached:
        _refresh_cached_youtube(cached)
        plan = {
            "title": cached.title,
            "summary": cached.summary,
            "destination": cached.destination,
            "stages": cached.stages,
            "youtube_available": cached.youtube_available,
            "resource_warnings": cached.resource_warnings or [],
            "ranking_note": (
                "Videos are ranked by YouTube search relevance and title/topic match; "
                "view count is a popularity signal, not a guarantee of teaching quality."
            ),
        }
        return cached, plan, reused
    try:
        cache, plan = _create_plan(
            goal, normalized_goal, cache_key, goal_embedding, model_name
        )
        return cache, plan, False
    except (RagError, RagProviderError, CourseResourceError):
        db.session.rollback()
        raise


def grade_stage_coding_answer(stage, answer):
    if not isinstance(answer, str) or not answer.strip():
        raise RagError("Write a response to the stage coding question.")
    if len(answer) > COURSE_CODING_MAX_LENGTH:
        raise RagError(
            f"Keep the coding answer under {COURSE_CODING_MAX_LENGTH} characters."
        )
    question = stage["coding_question"]
    query = " ".join([
        question["topic"],
        question["prompt"],
        *stage["topics"],
        *question["requirements"],
    ])
    references = retrieve(query, limit=4)
    excerpts = [
        {
            "title": reference["title"],
            "url": reference["url"],
            "content": reference["content"],
        }
        for reference in references
    ]
    return evaluate_course_code(question, answer.strip(), excerpts)
