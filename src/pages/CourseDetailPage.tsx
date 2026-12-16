import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedCourses } from '../lib/store'
import {
  getCompletedLessons,
  toggleLessonComplete,
} from '../lib/platformStore'
import type { Course, CourseLesson } from '../data/mockData'
import { safeExternalUrl } from '../lib/format'

function lessonsFor(course: Course): CourseLesson[] {
  if (course.lessons && course.lessons.length > 0) return course.lessons
  // No invented placeholder lessons: an empty course shows its published
  // topics honestly until real lesson content is added by an admin.
  return []
}

export default function CourseDetailPage() {
  const { courseId } = useParams()
  const { user } = useAuth()
  const [courses, setCourses] = useState<Course[]>([])
  const [completed, setCompleted] = useState<string[]>([])
  const [openLesson, setOpenLesson] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getPublishedCourses()
      .then(setCourses)
      .finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    if (user) setCompleted(getCompletedLessons(user.id))
  }, [user])

  const course = courses.find((c) => c.id === courseId)
  const lessons = useMemo(() => (course ? lessonsFor(course) : []), [course])
  const groups = useMemo(() => {
    const map = new Map<string, CourseLesson[]>()
    for (const lesson of lessons) {
      map.set(lesson.moduleTitle, [...(map.get(lesson.moduleTitle) ?? []), lesson])
    }
    return [...map.entries()]
  }, [lessons])

  if (loading) {
    return (
      <div className="flex h-40 items-center justify-center">
        <span className="material-symbols-outlined animate-spin text-[28px] text-primary" aria-label="Loading">
          progress_activity
        </span>
      </div>
    )
  }

  if (!course) {
    return (
      <div className="mx-auto flex w-full max-w-[860px] flex-col items-start gap-3 py-10">
        <p className="text-[20px] font-bold text-on-surface">Course not found</p>
        <Link
          to="/courses"
          className="flex items-center gap-1 text-[12px] font-semibold text-primary-container hover:text-primary"
        >
          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_back</span>
          Back to Resource Hub
        </Link>
      </div>
    )
  }

  const done = lessons.filter((l) => completed.includes(l.id)).length
  const pct = lessons.length ? Math.round((done / lessons.length) * 100) : 0

  const toggle = (lessonId: string) => {
    if (!user) return
    setCompleted(toggleLessonComplete(user.id, lessonId))
  }

  return (
    <div className="mx-auto flex w-full max-w-[860px] flex-col gap-8 pb-10">
      <Link
        to="/courses"
        className="flex w-max items-center gap-1 text-[12px] font-semibold text-on-surface-variant transition-colors hover:text-on-surface"
      >
        <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_back</span>
        Resource Hub
      </Link>

      <section className={`relative overflow-hidden rounded-2xl bg-gradient-to-br ${course.gradient} p-6 text-white sm:p-8`}>
        <div className="absolute inset-0 bg-gradient-to-r from-black/55 via-black/30 to-transparent" aria-hidden="true" />
        <span
          className="material-symbols-outlined absolute -right-4 -top-5 text-[150px] text-white/15"
          aria-hidden="true"
          style={{ fontVariationSettings: "'FILL' 1" }}
        >
          {course.icon}
        </span>
        <div className="relative z-10 flex flex-col gap-4">
          <p className="text-[11px] font-semibold text-white/75">
            {groups.length} modules · {course.free ? 'Free access' : course.price ?? 'Paid'}
          </p>
          <h1 className="max-w-[24ch] text-[30px] font-bold leading-9 tracking-[-0.03em] text-white text-balance">
            {course.title}
          </h1>
          <p className="max-w-[62ch] text-[13px] leading-6 text-white/80">
            {course.description}
          </p>
          <div className="mt-1 max-w-sm">
            <div className="flex items-center justify-between text-[11px] text-white/75">
              <span>{done} of {lessons.length} lessons complete</span>
              <span className="font-bold text-white tabular-nums">{pct}%</span>
            </div>
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-white/20">
              <div
                className="h-full rounded-full bg-white transition-all"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      <div className="flex flex-col gap-5">
        {groups.length === 0 && (
          <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface-container-lowest p-5">
            <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">Lessons coming soon</h2>
            <p className="text-[13px] leading-6 text-on-surface-variant">
              The lesson content for this course has not been published yet. In the meantime, use the
              Resource Hub downloads and ask a mentor in your sprint if you need help with:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {course.topics.map((topic) => (
                <span key={topic} className="rounded-full bg-surface-container-low px-2.5 py-1 text-[10px] font-medium text-on-surface">
                  {topic}
                </span>
              ))}
            </div>
          </section>
        )}
        {groups.map(([moduleTitle, moduleLessons]) => {
          const moduleDone = moduleLessons.filter((lesson) => completed.includes(lesson.id)).length
          return (
            <section
              key={moduleTitle}
              className="flex flex-col gap-3 rounded-2xl border border-line bg-surface-container-lowest p-5"
            >
              <div className="flex items-baseline justify-between gap-4">
                <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">
                  {moduleTitle}
                </h2>
                <span className="text-[11px] text-on-surface-variant tabular-nums">
                  {moduleDone}/{moduleLessons.length} done
                </span>
              </div>

              <div className="border-t border-line">
                {moduleLessons.map((lesson) => {
                  const isDone = completed.includes(lesson.id)
                  const isOpen = openLesson === lesson.id
                  return (
                    <div key={lesson.id} className="border-b border-line last:border-0">
                      <button
                        type="button"
                        onClick={() => setOpenLesson(isOpen ? null : lesson.id)}
                        className="flex w-full items-center gap-3 py-3 text-left"
                      >
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${
                            isDone
                              ? 'border-secondary/25 bg-secondary-container text-secondary'
                              : 'border-line text-on-surface-variant'
                          }`}
                        >
                          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                            {isDone ? 'check' : 'play_arrow'}
                          </span>
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13px] font-semibold text-on-surface">
                            {lesson.title}
                          </span>
                          <span className="block text-[11px] text-on-surface-variant">
                            {lesson.duration ?? 'Self-paced'}
                          </span>
                        </span>
                        <span className="material-symbols-outlined text-[18px] text-on-surface-variant" aria-hidden="true">
                          {isOpen ? 'expand_less' : 'expand_more'}
                        </span>
                      </button>

                      {isOpen && (
                        <div className="flex flex-col gap-3 pb-4 pl-11 pr-1">
                          <p className="max-w-[68ch] text-[12px] leading-6 text-on-surface-variant">
                            {lesson.content}
                          </p>
                          {lesson.resourceLabel && safeExternalUrl(lesson.resourceUrl) && (
                            <a
                              href={safeExternalUrl(lesson.resourceUrl)}
                              target="_blank"
                              rel="noreferrer"
                              className="flex w-max items-center gap-1 text-[11px] font-semibold text-primary-container hover:text-primary"
                            >
                              <span className="material-symbols-outlined text-[14px]" aria-hidden="true">download</span>
                              {lesson.resourceLabel}
                            </a>
                          )}
                          <button
                            type="button"
                            onClick={() => toggle(lesson.id)}
                            className={`flex h-9 w-max items-center gap-1.5 rounded-md px-3 text-[12px] font-semibold transition-colors ${
                              isDone
                                ? 'border border-secondary/25 text-secondary'
                                : 'bg-primary-container text-white hover:opacity-95'
                            }`}
                          >
                            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                              {isDone ? 'task_alt' : 'check'}
                            </span>
                            {isDone ? 'Completed' : 'Mark as complete'}
                          </button>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </section>
          )
        })}
      </div>

      {(course.resources?.length ?? 0) > 0 && (
        <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface-container-lowest p-5">
          <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">
            Course downloads
          </h2>
          <div className="border-t border-line">
            {course.resources?.map((resource) =>
              safeExternalUrl(resource.url) ? (
                <a
                  key={resource.label}
                  href={safeExternalUrl(resource.url)}
                  target="_blank"
                  rel="noreferrer"
                  className="group flex items-center gap-3 border-b border-line py-3 last:border-0"
                >
                  <span className="material-symbols-outlined text-[17px] text-on-surface-variant" aria-hidden="true">
                    description
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[13px] text-on-surface transition-colors group-hover:text-primary-container">
                    {resource.label}
                  </span>
                  <span className="material-symbols-outlined text-[15px] text-on-surface-variant/60" aria-hidden="true">
                    arrow_outward
                  </span>
                </a>
              ) : null,
            )}
          </div>
        </section>
      )}
    </div>
  )
}
