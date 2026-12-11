import type { AdminCounts, AdminLearnerRecord, AdminLearnerSummary, AssessmentAttempt, AssessmentHistoryItem, AssessmentResult, AssessmentSkill, CareerRole, CopilotResponse, CopilotTurn, CourseCoachSource, CourseCoachTurn, CourseEnrollment, CourseStageAttempt, HealthStatus, LearningRoadmap, ProfileInput, RoadmapProgressEvent, SkillAnalysis, SkillGapAnalysis, SkillGapComparison, SkillGapHistoryItem, StudentProfile, UserIdentity } from '../types/api'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  fields?: Record<string, string>
  constructor(message: string, fields?: Record<string, string>) {
    super(message)
    this.name = 'ApiError'
    this.fields = fields
  }
}

async function request<T>(path: string, options: { method?: string; body?: unknown; csrf?: string } = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      method: options.method ?? 'GET',
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...(options.csrf ? { 'X-CSRF-Token': options.csrf } : {}),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch {
    throw new ApiError('The learning service could not be reached. Check that the backend is running.')
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => ({})) as { error?: string; fields?: Record<string, string> }
  if (!response.ok) throw new ApiError(data.error ?? `The learning service returned an error (${response.status}).`, data.fields)
  return data as T
}

export const api = {
  health: () => request<HealthStatus>('/api/health'),
  session: () => request<{ authenticated: false } | { authenticated: true; user: UserIdentity; csrf_token: string }>('/api/auth/session'),
  register: (input: { full_name: string; email: string; password: string }) => request<{ user: UserIdentity; csrf_token: string }>('/api/auth/register', { method: 'POST', body: input }),
  login: (input: { email: string; password: string }) => request<{ user: UserIdentity; csrf_token: string }>('/api/auth/login', { method: 'POST', body: input }),
  logout: (csrf: string) => request<{ message: string }>('/api/auth/logout', { method: 'POST', csrf }),
  profile: () => request<{ profile: StudentProfile }>('/api/profile'),
  updateProfile: (input: ProfileInput, csrf: string) => request<{ profile: StudentProfile }>('/api/profile', { method: 'PUT', body: input, csrf }),
  assessmentSkills: () => request<{ skills: AssessmentSkill[]; question_source: string; question_count_per_skill: number }>('/api/assessments/skills'),
  skillAnalysis: () => request<SkillAnalysis>('/api/assessments/skill-analysis'),
  startAssessment: (skill_key: string, duration_minutes: number, csrf: string, mode: 'baseline' | 'practice' = 'baseline') => request<{ attempt: AssessmentAttempt; resumed: boolean }>('/api/assessments/start', { method: 'POST', body: { skill_key, duration_minutes, mode }, csrf }),
  assessmentQuestions: (attempt_id: number) => request<{ attempt: AssessmentAttempt }>(`/api/assessments/questions?attempt_id=${attempt_id}`),
  answerAssessment: (attempt_id: number, question_id: string, answer: string, csrf: string) => request<{ attempt: AssessmentAttempt }>('/api/assessments/answer', { method: 'POST', body: { attempt_id, question_id, answer }, csrf }),
  submitAssessment: (attempt_id: number, csrf: string) => request<{ result: AssessmentResult }>('/api/assessments/submit', { method: 'POST', body: { attempt_id }, csrf }),
  assessmentResult: (attempt_id: number) => request<{ result: AssessmentResult }>(`/api/assessments/results/${attempt_id}`),
  assessmentHistory: () => request<{ history: AssessmentHistoryItem[] }>('/api/assessments/history'),
  careers: () => request<{ careers: CareerRole[] }>('/api/careers'),
  career: (careerId: string) => request<{ career: CareerRole }>(`/api/careers/${encodeURIComponent(careerId)}`),
  analyzeSkillGap: (careerId: string, csrf: string) => request<{ analysis: SkillGapAnalysis }>('/api/skill-gap/analyze', { method: 'POST', body: { career_id: careerId }, csrf }),
  latestSkillGap: () => request<{ selected_career_id: string | null; selected_career_title: string | null; analysis: SkillGapAnalysis | null }>('/api/skill-gap/latest'),
  skillGapAnalysis: (analysisId: number) => request<{ analysis: SkillGapAnalysis }>(`/api/skill-gap/analysis/${analysisId}`),
  skillGapHistory: () => request<{ history: SkillGapHistoryItem[] }>('/api/skill-gap/history'),
  compareCareers: (careerIds: string[]) => request<{ comparisons: SkillGapComparison[]; methodology: string }>(`/api/skill-gap/career-comparison?career_ids=${encodeURIComponent(careerIds.join(','))}`),
  generateRoadmap: (settings: { hours_per_day?: number; hours_per_week?: number; days_per_week?: number; target_duration_weeks?: number }, csrf: string) => request<{ roadmap: LearningRoadmap }>('/api/roadmaps/generate', { method: 'POST', body: settings, csrf }),
  quickStartJourney: (goal: string, csrf: string) => request<{ career: { career_id: string; title: string }; analysis: SkillGapAnalysis; roadmap: LearningRoadmap }>('/api/roadmaps/quick-start', { method: 'POST', body: { goal }, csrf }),
  roadmapHistory: () => request<{ roadmaps: LearningRoadmap[] }>('/api/roadmaps'),
  latestRoadmap: () => request<{ roadmap: LearningRoadmap | null }>('/api/roadmaps/latest'),
  roadmap: (id: number) => request<{ roadmap: LearningRoadmap }>(`/api/roadmaps/${id}`),
  updateRoadmapSettings: (id: number, settings: { hours_per_day: number; days_per_week: number; target_duration_weeks: number }, csrf: string) => request<{ roadmap: LearningRoadmap }>(`/api/roadmaps/${id}/settings`, { method: 'PUT', body: settings, csrf }),
  regenerateRoadmap: (id: number, settings: Record<string, number>, csrf: string) => request<{ roadmap: LearningRoadmap }>(`/api/roadmaps/${id}/regenerate`, { method: 'POST', body: settings, csrf }),
  roadmapProgress: (id: number) => request<{ progress: LearningRoadmap['progress']; events: RoadmapProgressEvent[] }>(`/api/roadmaps/${id}/progress`),
  updateRoadmapProgress: (id: number, item_id: number, progress_percent: number, note: string, csrf: string) => request<{ roadmap: LearningRoadmap; progress: LearningRoadmap['progress'] }>(`/api/roadmaps/${id}/progress`, { method: 'POST', body: { item_id, progress_percent, note }, csrf }),
  ragStatus: () => request<{ ready: boolean; indexed_source_count: number; indexed_chunk_count: number; provider: string }>('/api/resources/status'),
  askLearningAssistant: (question: string, csrf: string) => request<{ answer: string; sources: { citation: number; title: string; url: string; license: string; license_url: string }[] }>('/api/resources/chat', { method: 'POST', body: { question }, csrf }),
  chatCopilot: (message: string, history: CopilotTurn[], csrf: string) => request<CopilotResponse>('/api/resources/copilot', { method: 'POST', body: { message, history }, csrf }),
  generateCourse: (goal: string, csrf: string) => request<{ enrollment: CourseEnrollment; cache_hit: boolean; already_enrolled: boolean }>('/api/courses/generate', { method: 'POST', body: { goal }, csrf }),
  currentCourse: () => request<{ enrollment: CourseEnrollment | null }>('/api/courses/current'),
  courseEnrollment: (id: number) => request<{ enrollment: CourseEnrollment }>(`/api/courses/enrollments/${id}`),
  courseSyllabusUrl: (id: number) => `/api/courses/enrollments/${id}/syllabus.pdf`,
  startStageAssessment: (enrollmentId: number, stageIndex: number, csrf: string) => request<{ attempt: CourseStageAttempt; resumed: boolean }>(`/api/courses/enrollments/${enrollmentId}/stages/${stageIndex}/attempts`, { method: 'POST', body: {}, csrf }),
  courseStageAttempt: (attemptId: number) => request<{ attempt: CourseStageAttempt }>(`/api/courses/attempts/${attemptId}`),
  submitStageAssessment: (attemptId: number, answers: Record<string, string>, codingAnswer: string, csrf: string) => request<{ attempt: CourseStageAttempt }>(`/api/courses/attempts/${attemptId}/submit`, { method: 'POST', body: { answers, coding_answer: codingAnswer }, csrf }),
  coachOnStageResult: (attemptId: number, question: string, history: CourseCoachTurn[], csrf: string) => request<{ answer: string; sources: CourseCoachSource[] }>(`/api/courses/attempts/${attemptId}/coach`, { method: 'POST', body: { question, history }, csrf }),
  adminOverview: () => request<{ counts: AdminCounts }>('/api/admin/overview'),
  adminLearners: (limit = 50, offset = 0) => request<{ learners: AdminLearnerSummary[]; total: number; limit: number; offset: number }>(`/api/admin/learners?limit=${limit}&offset=${offset}`),
  adminLearner: (userId: number) => request<{ learner: AdminLearnerRecord }>(`/api/admin/learners/${userId}`),
}
