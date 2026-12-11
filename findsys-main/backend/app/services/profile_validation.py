"""Validation and serialization for student profile API payloads."""

from datetime import date

EDUCATION_LEVELS = {"high_school", "diploma", "undergraduate", "postgraduate", "doctorate", "other"}
ACADEMIC_YEARS = {"1st year", "2nd year", "3rd year", "4th year", "5th year", "final year", "completed", "other"}
SKILL_CATEGORIES = {"programming_language", "technical", "non_technical"}
PROFICIENCY_LEVELS = {"beginner", "intermediate", "advanced"}
LEARNING_STYLES = {"visual", "auditory", "reading_writing", "hands_on", "mixed"}
LEARNING_DURATIONS = {"4 weeks", "8 weeks", "12 weeks", "6 months", "1 year"}
WEEK_DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}


def _required_text(data, key, label, maximum, errors, minimum=1):
    value = data.get(key)
    if not isinstance(value, str):
        errors[key] = f"{label} is required."
        return ""
    value = value.strip()
    if not minimum <= len(value) <= maximum:
        errors[key] = f"{label} must be between {minimum} and {maximum} characters."
    return value


def _string_list(value, key, label, errors, maximum_items=20, item_maximum=80, required=False):
    if not isinstance(value, list):
        errors[key] = f"{label} must be a list."
        return []
    cleaned, seen = [], set()
    for item in value:
        if not isinstance(item, str):
            errors[key] = f"{label} entries must be text."
            continue
        item = item.strip()
        if not item:
            continue
        if len(item) > item_maximum:
            errors[key] = f"Each {label.lower()} entry must be {item_maximum} characters or fewer."
        folded = item.casefold()
        if folded not in seen:
            seen.add(folded)
            cleaned.append(item)
    if len(cleaned) > maximum_items:
        errors[key] = f"You can add up to {maximum_items} {label.lower()} entries."
    if required and not cleaned:
        errors[key] = f"Add at least one {label.lower()} entry."
    return cleaned


def validate_profile(payload):
    if not isinstance(payload, dict):
        return None, {"profile": "Send profile details as a JSON object."}

    errors = {}
    profile = {
        "full_name": _required_text(payload, "full_name", "Full name", 120, errors),
        "country": _required_text(payload, "country", "Country", 100, errors),
        "education_level": payload.get("education_level"),
        "college": payload.get("college", ""),
        "degree": _required_text(payload, "degree", "Degree", 120, errors),
        "branch": _required_text(payload, "branch", "Branch or stream", 160, errors),
        "current_academic_year": payload.get("current_academic_year"),
        "desired_career_role": _required_text(payload, "desired_career_role", "Desired career role", 160, errors),
        "long_term_career_goal": _required_text(payload, "long_term_career_goal", "Long-term career goal", 1200, errors),
        "preferred_learning_style": payload.get("preferred_learning_style"),
        "preferred_learning_duration": payload.get("preferred_learning_duration"),
    }

    if not isinstance(profile["college"], str):
        errors["college"] = "College or university must be text."
        profile["college"] = ""
    profile["college"] = profile["college"].strip()
    if len(profile["college"]) > 160:
        errors["college"] = "College or university must be 160 characters or fewer."
    if not isinstance(profile["education_level"], str) or profile["education_level"] not in EDUCATION_LEVELS:
        errors["education_level"] = "Choose a valid education level."
    if not isinstance(profile["current_academic_year"], str) or profile["current_academic_year"] not in ACADEMIC_YEARS:
        errors["current_academic_year"] = "Choose a valid academic year."
    if not isinstance(profile["preferred_learning_style"], str) or profile["preferred_learning_style"] not in LEARNING_STYLES:
        errors["preferred_learning_style"] = "Choose a valid learning style."
    if not isinstance(profile["preferred_learning_duration"], str) or profile["preferred_learning_duration"] not in LEARNING_DURATIONS:
        errors["preferred_learning_duration"] = "Choose a valid learning duration."

    age = payload.get("age")
    if age in (None, ""):
        profile["age"] = None
    elif isinstance(age, int) and not isinstance(age, bool) and 13 <= age <= 100:
        profile["age"] = age
    else:
        errors["age"] = "Age must be a whole number from 13 to 100."

    graduation_year = payload.get("graduation_year")
    current_year = date.today().year
    earliest_year = current_year - 60 if profile["current_academic_year"] == "completed" else current_year
    if isinstance(graduation_year, int) and not isinstance(graduation_year, bool) and earliest_year <= graduation_year <= current_year + 15:
        profile["graduation_year"] = graduation_year
    else:
        errors["graduation_year"] = f"Graduation year must be between {earliest_year} and {current_year + 15}."

    try:
        raw_hours = payload.get("available_study_hours_per_day")
        if isinstance(raw_hours, bool):
            raise ValueError
        hours = float(raw_hours)
        if not 0.25 <= hours <= 16:
            raise ValueError
        profile["available_study_hours_per_day"] = hours
    except (TypeError, ValueError):
        errors["available_study_hours_per_day"] = "Study time must be between 0.25 and 16 hours per day."

    profile["career_interests"] = _string_list(payload.get("career_interests"), "career_interests", "Career interests", errors, required=True)
    profile["target_companies"] = _string_list(payload.get("target_companies", []), "target_companies", "Target companies", errors)

    weekly = payload.get("weekly_availability")
    if not isinstance(weekly, list) or any(not isinstance(day, str) or day not in WEEK_DAYS for day in weekly):
        errors["weekly_availability"] = "Choose valid days for weekly availability."
        profile["weekly_availability"] = []
    else:
        profile["weekly_availability"] = list(dict.fromkeys(weekly))
        if not profile["weekly_availability"]:
            errors["weekly_availability"] = "Choose at least one available day."

    skills = payload.get("skills")
    if not isinstance(skills, list) or not skills:
        errors["skills"] = "Add at least one skill."
        profile["skills"] = []
    else:
        profile["skills"] = []
        if len(skills) > 50:
            errors["skills"] = "You can add up to 50 skills."
        seen_names = set()
        for index, skill in enumerate(skills[:50]):
            field = f"skills.{index}"
            if not isinstance(skill, dict):
                errors[field] = "Each skill must include its name, type, and proficiency."
                continue
            name, category, proficiency = skill.get("name"), skill.get("category"), skill.get("proficiency")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
                errors[field] = "Skill names must be between 1 and 120 characters."
                continue
            name = name.strip()
            if name.casefold() in seen_names:
                errors[field] = "Skill names must be unique in your profile."
                continue
            seen_names.add(name.casefold())
            if (not isinstance(category, str) or category not in SKILL_CATEGORIES
                    or not isinstance(proficiency, str) or proficiency not in PROFICIENCY_LEVELS):
                errors[field] = "Choose a valid skill type and proficiency level."
                continue
            profile["skills"].append({"name": name, "category": category, "proficiency": proficiency})

    return (None, errors) if errors else (profile, None)


def serialize_profile(profile):
    return {
        "full_name": profile.display_name,
        "email": profile.user.email if profile.user else "",
        "age": profile.age,
        "country": profile.country or "",
        "education_level": profile.education_level or "",
        "college": profile.college or "",
        "degree": profile.degree or "",
        "branch": profile.branch or "",
        "current_academic_year": profile.current_academic_year or "",
        "graduation_year": profile.graduation_year,
        "skills": [
            {"name": skill.name, "category": skill.category or "technical", "proficiency": skill.level}
            for skill in profile.skills
        ],
        "desired_career_role": profile.career_goal or "",
        "career_interests": profile.interests or [],
        "target_companies": profile.target_companies or [],
        "long_term_career_goal": profile.long_term_career_goal or "",
        "available_study_hours_per_day": profile.available_hours_per_day,
        "preferred_learning_style": profile.preferred_learning_style or "",
        "preferred_learning_duration": profile.preferred_learning_duration or "",
        "weekly_availability": profile.weekly_availability or [],
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


def apply_profile(profile, values):
    profile.display_name = values["full_name"]
    profile.age = values["age"]
    profile.country = values["country"]
    profile.education_level = values["education_level"]
    profile.college = values["college"] or None
    profile.degree = values["degree"]
    profile.branch = values["branch"]
    profile.current_academic_year = values["current_academic_year"]
    profile.graduation_year = values["graduation_year"]
    profile.career_goal = values["desired_career_role"]
    profile.interests = values["career_interests"]
    profile.target_companies = values["target_companies"]
    profile.long_term_career_goal = values["long_term_career_goal"]
    profile.available_hours_per_day = values["available_study_hours_per_day"]
    profile.preferred_learning_style = values["preferred_learning_style"]
    profile.preferred_learning_duration = values["preferred_learning_duration"]
    profile.weekly_availability = values["weekly_availability"]

    existing = {skill.name.casefold(): skill for skill in profile.skills}
    incoming_names = set()
    for value in values["skills"]:
        folded = value["name"].casefold()
        incoming_names.add(folded)
        skill = existing.get(folded)
        if skill:
            skill.name = value["name"]
            skill.category = value["category"]
            skill.level = value["proficiency"]
        else:
            from ..models.skill import Skill

            profile.skills.append(Skill(name=value["name"], category=value["category"], level=value["proficiency"]))
    for folded, skill in existing.items():
        if folded not in incoming_names:
            profile.skills.remove(skill)
