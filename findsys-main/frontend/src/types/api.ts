export type HealthStatus = {
  status: 'ok' | 'degraded'
  service: string
  database: 'ok' | 'unavailable'
}

export type UserIdentity = { id: number; email: string; full_name: string; is_admin: boolean }
export type AdminCounts = {
  accounts: number; admin_accounts: number; assessment_attempts: number
  submitted_baseline_assessments: number; submitted_practice_assessments: number
  roadmaps: number; rag_sources: number; rag_chunks: number
}
export type AdminLearnerSummary = {
  id: number; email: string; full_name: string; is_admin: boolean; created_at: string
  career_goal: string | null; target_career: string | null; assessment_attempts: number
  submitted_baseline_assessments: number; submitted_practice_assessments: number
  mean_baseline_accuracy: number | null; roadmaps: number
}
export type AdminLearnerRecord = {
  id: number; email: string; full_name: string; is_admin: boolean; created_at: string
  career_goal: string | null; target_career: string | null
  skills: { name: string; category: string; proficiency: string }[]
  assessments: {
    attempt_id: number; skill_key: string; skill_name: string; status: string
    is_practice: boolean; started_at: string; submitted_at: string | null
    accuracy: number | null; proficiency: string | null; correct_count: number | null
    question_count: number | null; topics: { topic: string; accuracy: number; question_count: number }[]
  }[]
  roadmaps: { id: number; title: string; career_goal: string | null; status: string; created_at: string; progress: RoadmapProgress }[]
  skill_gap_history: {
    analysis_id: number; career_title: string; coverage_score: number | null
    assessment_coverage: number; assessed_requirement_count: number
    total_requirement_count: number; created_at: string
  }[]
}
export type SkillCategory = 'programming_language' | 'technical' | 'non_technical'
export type Proficiency = 'beginner' | 'intermediate' | 'advanced'
export type StudentSkill = { name: string; category: SkillCategory; proficiency: Proficiency }

export type StudentProfile = {
  full_name: string; email: string; age: number | null; country: string
  education_level: string; college: string; degree: string; branch: string
  current_academic_year: string; graduation_year: number | null; skills: StudentSkill[]
  desired_career_role: string; career_interests: string[]; target_companies: string[]
  long_term_career_goal: string; available_study_hours_per_day: number | null
  preferred_learning_style: string; preferred_learning_duration: string
  weekly_availability: string[]; updated_at: string | null
}

export type ProfileInput = Omit<StudentProfile, 'email' | 'updated_at'>

export type AssessmentSkill = { skill_key: string; name: string; category: string; description: string; question_count: number; last_accuracy: number | null; last_proficiency: string | null; assessed_at: string | null }
export type AssessmentQuestion = { question_id: string; order: number; skill_key: string; skill_name: string; topic: string; difficulty: string; question_type: string; prompt: string; options: string[]; marks: number; concept: string; source: 'curated'; selected_answer: string | null }
export type AssessmentAttempt = { attempt_id: number; skill_key: string; skill_name: string; status: string; is_practice: boolean; current_difficulty: string; target_question_count: number; served_question_count: number; answered_count: number; duration_seconds: number; remaining_seconds: number; questions: AssessmentQuestion[] }
export type TopicPerformance = { topic: string; question_count: number; correct_count: number; total_marks: number; awarded_marks: number; accuracy: number }
export type AssessmentAnswerReview = AssessmentQuestion & { correct_answer: string; explanation: string; is_correct: boolean | null; awarded_marks: number }
export type AssessmentResult = { result_id: number; attempt_id: number; skill_key: string; skill_name: string; is_practice: boolean; total_marks: number; awarded_marks: number; correct_count: number; incorrect_count: number; unanswered_count: number; question_count: number; accuracy: number; proficiency: string; thresholds: Record<string, number>; time_expired: boolean; submitted_at: string | null; topic_performance: TopicPerformance[]; answers?: AssessmentAnswerReview[] }
export type SkillAnalysis = { skills_assessed_count: number; total_skills: number; overall_accuracy: number | null; overall_proficiency: string | null; strongest_skills: { skill_key: string; skill_name: string; accuracy: number; proficiency: string }[]; weakest_skills: { skill_key: string; skill_name: string; accuracy: number; proficiency: string }[]; skills_not_assessed: AssessmentSkill[]; assessed_skills: { skill_key: string; skill_name: string; accuracy: number; proficiency: string }[]; recent_assessments: { attempt_id: number; skill_key: string; skill_name: string; accuracy: number; proficiency: string; assessed_at: string }[] }
export type AssessmentHistoryItem = { attempt_id: number; skill_key: string; skill_name: string; category: string; status: string; is_practice: boolean; accuracy: number | null; proficiency: string | null; question_count: number; correct_count: number | null; started_at: string; topic_performance: { topic: string; question_count: number; accuracy: number }[] }

export type CareerRequirement = { skill_key: string; skill_name: string; category: string; target_score: number; target_proficiency: string; importance_weight: number; recommended_priority: string; dependencies: string[]; rationale: string; assessment_available: boolean }
export type CareerRole = { career_id: string; title: string; description: string; requirement_count: number; requirements?: CareerRequirement[] }
export type SkillGapDetail = { requirement_id: number | null; skill_key: string; skill_name: string; category: string; current_score: number | null; target_score: number; gap: number | null; importance_weight: number; weighted_gap: number | null; priority_score: number; priority_class: string; priority_rank: number; assessment_status: string; assessment_confidence: number | null; assessment_proficiency: string | null; self_reported_level: string | null; assessment_attempt_id: number | null; assessment_accuracy: number | null; score_change: number | null; is_foundational: boolean; dependencies: string[]; dependent_skills?: string[]; topic_performance: { topic: string; accuracy: number; question_count: number }[]; explanation: string; priority_explanation: string; next_action: string; assessment_available: boolean; recommended_priority: string; rationale: string }
export type SkillGapAnalysis = { analysis_id: number; career_id: string; career_title: string; career_description?: string; coverage_score: number | null; coverage_scope: string; assessment_coverage: number; assessed_requirement_count: number; total_requirement_count: number; assessed_requirement_weight: number; total_requirement_weight: number; created_at: string; critical_gaps: SkillGapDetail[]; strongest_skills: SkillGapDetail[]; assessment_required: SkillGapDetail[]; recommended_priorities: SkillGapDetail[]; skill_results: SkillGapDetail[]; methodology?: Record<string, string> }
export type SkillGapHistoryItem = { analysis_id: number; career_id: string; career_title: string; coverage_score: number | null; assessment_coverage: number; assessed_requirement_count: number; total_requirement_count: number; created_at: string }
export type SkillGapComparison = Omit<SkillGapAnalysis, 'analysis_id' | 'created_at'>

export type RoadmapObjective = { id: number; statement: string; position: number; topic: string | null; estimated_hours: number }
export type RoadmapExercise = { id: number; title: string; exercise_type: string; instructions: string; expected_output: string; estimated_hours: number; position: number }
export type RoadmapCheckpoint = { id: number; title: string; completion_criteria: string; checkpoint_type: string; target_score: number | null; required: boolean; position: number; completed: boolean }
export type RoadmapItem = { id: number; title: string; target_skill: string; skill_key: string; category: string; item_type: string; position: number; estimated_hours: number; current_score: number | null; target_score: number; skill_gap: number | null; importance_weight: number; priority_score: number; priority_class: string; assessment_status: string; status: string; progress_percent: number; rationale: string; prerequisites: string[]; snapshot: { explanation?: string; priority_explanation?: string; dependency_names?: string[] }; objectives: RoadmapObjective[]; exercises: RoadmapExercise[]; checkpoints: RoadmapCheckpoint[] }
export type RoadmapPhase = { id: number; title: string; summary: string; position: number; estimated_hours: number; estimated_weeks: number; items: RoadmapItem[] }
export type RoadmapProgress = { total_items: number; completed_items: number; in_progress_items: number; progress_percent: number; completed_hours: number; estimated_hours: number }
export type RagRoadmapPlan = { kind: 'rag'; goal: string; summary: string; sources: { citation: number; title: string; url: string; license: string; license_url: string }[] }
export type LearningRoadmap = { id: number; title: string; career_goal: string; career_id: string; career_title: string; source_analysis_id: number; duration_weeks: number; target_duration_weeks: number; estimated_duration_weeks: number; available_hours_per_day: number; available_hours_per_week: number; days_per_week: number; estimated_hours: number; duration_feasible: boolean; settings: Record<string, unknown>; status: string; created_at: string; updated_at: string | null; generation_metadata: Record<string, unknown> & { planner?: RagRoadmapPlan }; progress: RoadmapProgress; phases: RoadmapPhase[]; items?: RoadmapItem[] }
export type RoadmapProgressEvent = { id: number; item_id: number; previous_percent: number; progress_percent: number; status: string; note: string | null; created_at: string }
export type CopilotTurn = { role: 'user' | 'assistant'; content: string }
export type CopilotAction = { type: 'navigate'; path: '/' | '/path' | '/skill-gap' | '/analytics' | '/assessments' | `/assessments/${string}/start`; label: string }
export type CopilotResponse = { reply: string; sources: { citation: number; title: string; url: string; license: string; license_url: string }[]; action: CopilotAction | null }
export type CourseSource = { title: string; url: string; license: string; license_url: string }
export type CourseVideo = {
  video_id: string; title: string; channel: string; url: string; thumbnail_url: string
  published_at: string; duration: string; view_count: number | null; title_relevance: number
}
export type CourseStage = {
  index: number; title: string; summary: string; outcome: string; estimated_hours: number
  objectives: string[]; topics: string[]; sources: CourseSource[]; youtube_videos: CourseVideo[]
  pass_percent: number; exam_question_count: number; coding_question_count: number
  syllabus_url: string
  status: 'available' | 'locked' | 'completed'; latest_score: number | null
  latest_passed: boolean | null; attempt_id: number | null
}
export type CourseEnrollment = {
  enrollment_id: number; status: 'active' | 'paused' | 'completed'; current_stage: number
  goal: string; created_at: string
  course: {
    title: string; summary: string; destination: string; stages: CourseStage[]
    youtube_available: boolean; resource_warnings: string[]; ranking_note: string
    syllabus_url: string
  }
}
export type CourseQuestion = {
  index: number; topic: string; difficulty: 'beginner' | 'intermediate' | 'advanced'
  prompt: string; options: string[]
}
export type CourseCodingQuestion = {
  topic: string; language: string; prompt: string; requirements: string[]; rubric: string[]
}
export type CourseCodingReview = {
  topic: string; language: string; answer: string; score: number | null; max_score: number
  feedback: string; strengths: string[]; improvements: string[]
}
export type CourseReviewQuestion = Omit<CourseQuestion, 'index'> & {
  question_number: number; selected_answer: string | null; correct_answer: string
  is_correct: boolean | null; explanation: string
}
export type CourseAssessmentResult = {
  score_percent: number; correct_count: number; incorrect_count: number
  unanswered_count: number; total_questions: number; total_marks: number
  awarded_marks: number; passed: boolean; pass_percent: number
  topic_breakdown: { topic: string; question_count: number; correct_count: number; accuracy: number }[]
  weak_topics: string[]; review: CourseReviewQuestion[]; coding_review: CourseCodingReview
}
export type CourseStageAttempt = {
  attempt_id: number; stage_index: number; stage_title: string; pass_percent: number
  status: 'in_progress' | 'submitted'; syllabus_url: string
  questions: CourseQuestion[]; coding_question: CourseCodingQuestion
  result?: CourseAssessmentResult
}
export type CourseCoachTurn = { role: 'user' | 'assistant'; content: string }
export type CourseCoachSource = {
  citation: number; title: string; url: string; license: string; license_url: string
}
